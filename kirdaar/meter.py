"""A Sarvam client for experiments: shared rate limit, spending cap and usage log.

Several processes can share one folder (KIRDAAR_METER); the rate limit is common
to all of them, and each name (KIRDAAR_WHO) has its own cap in rupees.

Nothing is spent without a limit for everyone together: the file "limit" in that
folder holds the most, in rupees, that all logs may add up to. No file, no calls.
"""
import json
import os
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from .sarvam import NO_CREDITS, Sarvam, SarvamError

try:
    import fcntl
except ImportError:  # Windows: no shared rate limit between processes
    fcntl = None

PER_MINUTE = 50  # chat requests; the pay-as-you-go limit is 60
# Rupees per million tokens: input, cached input, output.
PRICES = {"sarvam-105b": (29.28, 10.98, 73.2), "sarvam-105b-conversations": (29.28, 10.98, 73.2),
          "sarvam-prism": (4, 4, 0), "embeddinggemma-2": (2, 2, 0)}
# Rupees per character spoken, and per second heard (docs.sarvam.ai pricing, pay as you go).
SPEECH = {"bulbul:v3": 3 / 1000, "bulbul:v4-flash": 2 / 1000}
HEARING = 0.49 / 60
TRANSLATING = 20 / 10_000  # per character


class OverBudget(RuntimeError):
    pass


class Metered(Sarvam):
    def __init__(self, *args, **kw):
        super().__init__(*args, **kw)
        self.folder = Path(os.environ.get("KIRDAAR_METER", Path(tempfile.gettempdir()) / "kirdaar-meter"))
        self.folder.mkdir(parents=True, exist_ok=True)
        self.who = os.environ.get("KIRDAAR_WHO", "me")
        self.cap = float(os.environ.get("KIRDAAR_CAP", 75))
        self.local = threading.local()  # .calls: usage of this thread's calls, for reports

    def spent(self, who: str | None = None) -> float:
        """Rupees spent under one name, or by everyone for "*"."""
        return sum(json.loads(l)["rupees"] for log in self.folder.glob(f"{who or self.who}.log")
                   for l in log.read_text().splitlines())

    def _check_limits(self):
        if self.spent() >= self.cap:
            raise OverBudget(f"{self.who} has spent its ₹{self.cap:.0f}")
        limit = self.folder / "limit"
        most = float(limit.read_text()) if limit.exists() else 0.0
        if self.spent("*") >= most:
            raise OverBudget(f"The shared limit of ₹{most:.0f} is used up. Raise it in {limit} only with the owner's yes.")

    def _wait_for_slot(self):
        if not fcntl:
            return
        while True:
            with open(self.folder / "slots", "a+") as f:
                fcntl.flock(f, fcntl.LOCK_EX)
                f.seek(0)
                now = time.time()
                recent = [t for t in map(float, f.read().split()) if now - t < 60]
                if len(recent) < PER_MINUTE:
                    f.seek(0); f.truncate()
                    f.write("\n".join(map(str, [*recent, now])))
                    return
                pause = 60 - (now - recent[0])
            time.sleep(max(pause, 0.2))

    def _allow(self, path):
        self._check_limits()
        if "chat" in path:
            self._wait_for_slot()

    def _record(self, path, body, start, usage, **more):
        tokens = usage.get("prompt_tokens") or usage.get("input_tokens") or usage.get("total_tokens") or 0
        cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
        out = usage.get("completion_tokens") or 0
        fresh_price, cached_price, out_price = PRICES.get(body.get("model"), (0, 0, 0))
        rupees = ((tokens - cached) * fresh_price + cached * cached_price + out * out_price) / 1e6
        if path.startswith("/text-to-speech"):
            more["characters"] = len(body["text"])
            rupees = len(body["text"]) * SPEECH[body["model"]]
        if path == "/translate":
            rupees = len(body["input"]) * TRANSLATING
        rupees += more.get("heard", 0) * HEARING
        row = {"path": path, "seconds": round(time.time() - start, 2), "tokens": tokens, "cached": cached,
               "out": out, "rupees": rupees, "at": round(time.time(), 2), **more}
        with open(self.folder / f"{self.who}.log", "a") as f:
            f.write(json.dumps(row) + "\n")
        if hasattr(self.local, "calls"):
            self.local.calls.append(row)
        return rupees

    def _post(self, path, body=None, **form):
        self._allow(path)
        start = time.time()
        data = super()._post(path, body, **form)
        more = {"heard": seconds(form["files"]["file"][1])} if path == "/speech-to-text" else {}
        self._record(path, body or {}, start, data.get("usage") or {}, **more)
        return data

    def _stream(self, path, body):
        self._allow(path)
        start, first = time.time(), None
        try:
            for data in super()._stream(path, body):
                first = first or round(time.time() - start, 2)
                yield data
        finally:  # also when the caller stops early: all the text asked for is still charged
            if first:
                self._record(path, body, start, {}, first=first)


class Daily(Metered):
    """For the public site: at most so many rupees a day, counted from midnight in India.

    Past that, calls fail as they do when the account is empty, so readers get the same
    polite message. The count is kept in memory and starts again if the server restarts."""
    def __init__(self, most: float, *args, **kw):
        super().__init__(*args, **kw)
        self.most, self.day, self.today, self.counting = most, None, 0.0, threading.Lock()

    def _allow(self, path):
        with self.counting:
            day = int((time.time() + 5.5 * 3600) // 86400)
            if day != self.day:
                self.day, self.today = day, 0.0
            if self.today >= self.most:
                raise SarvamError(path, NO_CREDITS, f"today's ₹{self.most:.0f} is spent")

    def _record(self, *args, **more):
        rupees = super()._record(*args, **more)
        with self.counting:
            self.today += rupees
        return rupees


def seconds(audio: bytes) -> float:
    """Length of a recording in any format; 30, the longest allowed, if it can't be read."""
    try:
        raw = subprocess.run(["ffmpeg", "-v", "quiet", "-i", "-", "-f", "s16le", "-ac", "1", "-ar", "8000", "-"],
                             input=audio, capture_output=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        raw = b""
    return round(len(raw) / 16000, 2) or 30.0
