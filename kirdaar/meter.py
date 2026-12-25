"""A Sarvam client for experiments: shared rate limit, spending cap and usage log.

Several processes can share one folder (KIRDAAR_METER); the rate limit is common
to all of them, and each name (KIRDAAR_WHO) has its own cap in rupees.

Nothing is spent without a limit for everyone together: the file "limit" in that
folder holds the most, in rupees, that all logs may add up to. No file, no calls.
"""
import fcntl
import json
import os
import tempfile
import threading
import time
from pathlib import Path

from .sarvam import Sarvam

PER_MINUTE = 50  # chat requests; the pay-as-you-go limit is 60
# Rupees per million tokens: input, cached input, output.
PRICES = {"sarvam-105b": (29.28, 10.98, 73.2), "sarvam-105b-conversations": (29.28, 10.98, 73.2),
          "sarvam-prism": (4, 4, 0), "embeddinggemma-2": (2, 2, 0)}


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

    def _post(self, path, body=None, **form):
        self._check_limits()
        if "chat" in path:
            self._wait_for_slot()
        start = time.time()
        data = super()._post(path, body, **form)
        u = data.get("usage") or {}
        tokens = u.get("prompt_tokens") or u.get("input_tokens") or u.get("total_tokens") or 0
        cached = (u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
        out = u.get("completion_tokens") or 0
        fresh_price, cached_price, out_price = PRICES.get((body or {}).get("model"), (0, 0, 0))
        row = {"path": path, "seconds": round(time.time() - start, 2), "tokens": tokens, "cached": cached,
               "out": out, "rupees": ((tokens - cached) * fresh_price + cached * cached_price + out * out_price) / 1e6}
        with open(self.folder / f"{self.who}.log", "a") as f:
            f.write(json.dumps(row) + "\n")
        if hasattr(self.local, "calls"):
            self.local.calls.append(row)
        return data
