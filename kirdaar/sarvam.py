"""Small client for the Sarvam endpoints Kirdaar uses."""
import base64
import json
import os
import random
import time
from collections.abc import Iterator

import httpx

URL = "https://api.sarvam.ai"
RETRY = {429, 500, 502, 503}
NO_CREDITS = 402
RATE = 24000  # samples a second in streamed speech; the most the streaming endpoint allows


class SarvamError(RuntimeError):
    def __init__(self, path: str, status: int, details: str):
        super().__init__(f"Sarvam {path} returned {status}: {details[:300]}")
        self.status = status


class Sarvam:
    def __init__(self, key: str | None = None, transport: httpx.BaseTransport | None = None):
        key = key or os.environ.get("SARVAM_API_KEY")
        if not key:
            raise RuntimeError("SARVAM_API_KEY is not set")
        self.http = httpx.Client(base_url=URL, headers={"api-subscription-key": key},
                                 timeout=90, transport=transport,
                                 # A new connection costs about 0.2s; keep them between turns.
                                 limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=120))

    def _post(self, path: str, body: dict | None = None, hurry: float | None = None, **form) -> dict:
        """`hurry`: ask again if the first request takes longer than this many seconds."""
        for attempt in range(5):
            wait = hurry if hurry and attempt == 0 else 90
            try:
                r = self.http.post(path, json=body, timeout=httpx.Timeout(90, read=wait), **form)
            except (httpx.ReadTimeout, httpx.RemoteProtocolError):  # slow, or an idle connection had closed
                if attempt:
                    raise
                continue
            if r.status_code not in RETRY or attempt == 4:
                break
            time.sleep(2 ** (attempt + 1) + random.random())
        if r.is_error:
            raise SarvamError(path, r.status_code, r.text)
        return r.json()

    def chat(self, messages: list[dict], model: str = "sarvam-105b", max_tokens: int = 700,
             reasoning_effort: str = "none") -> str:
        # "none" must be the string: null leaves reasoning on, which can use up
        # max_tokens and return an empty reply.
        data = self._post("/v2/chat/completions", {
            "model": model, "messages": messages, "max_tokens": max_tokens,
            "reasoning_effort": reasoning_effort})
        text = data["choices"][0]["message"].get("content")
        if not text or not text.strip():
            raise RuntimeError("Sarvam returned an empty reply")
        return text.strip()

    def _stream(self, path: str, body: dict) -> Iterator[bytes]:
        """The raw response, piece by piece. Retries only before anything has arrived."""
        for attempt in range(5):
            begun = False
            try:
                with self.http.stream("POST", path, json=body) as r:
                    if r.is_success:
                        for data in r.iter_raw():
                            begun = True
                            yield data
                        return
                    r.read()
            except httpx.RemoteProtocolError:  # an idle connection had closed
                if begun or attempt:
                    raise
                continue
            if r.status_code not in RETRY or attempt == 4:
                raise SarvamError(path, r.status_code, r.text)
            time.sleep(2 ** (attempt + 1) + random.random())

    def yes_no(self, state: dict, questions: dict[str, str], choose: dict | None = None) -> dict:
        """Ask Prism yes/no questions; returns the probability of yes for each.

        `choose` may add questions with named options, answered in the same request:
        {id: (question, {option: what it means})}. Their answer is the option's name."""
        picks = {k: {"type": "choice", "instructions": q, "criteria": options}
                 for k, (q, options) in (choose or {}).items()}
        data = self._post("/v2/systemone", {
            "model": "sarvam-prism", "state": state,
            "questions": {k: {"type": "noul", "instructions": q} for k, q in questions.items()} | picks},
            hurry=1.2)  # nearly always 0.4s, but now and then 3 or more
        return {k: data["answers"][k]["noul"] for k in questions} | {
            k: data["answers"][k]["choice"] for k in picks}

    def embed(self, texts: list[str]) -> list[list[float]]:
        """One unit vector of 768 numbers per text."""
        data = self._post("/v2/embeddings", {"model": "embeddinggemma-2", "input": texts})
        return [d["embedding"] for d in sorted(data["data"], key=lambda d: d["index"])]

    def translate(self, text: str, language: str) -> str:
        """English into an Indian language. Up to 2,000 characters.

        Not with Mayura: its everyday mode keeps hard words in English, which are the ones a reader is stuck on."""
        return self._post("/translate", {
            "model": "sarvam-translate:v1", "input": text,
            "source_language_code": "en-IN", "target_language_code": f"{language}-IN"})["translated_text"].strip()

    def listen(self, audio: bytes, language: str, names: list[str]) -> str:
        """Speech to text with Saaras. Up to 30 seconds; the format is detected."""
        data = self._post("/speech-to-text", files={"file": ("speech", audio)}, data={
            "model": "saaras:v4", "mode": "transcribe", "language_code": f"{language}-IN",
            "keyterms": json.dumps(names, ensure_ascii=False)})
        return (data.get("transcript") or "").strip()

    def speak(self, text: str, language: str, voice: dict) -> bytes:
        """Text to speech with Bulbul, as a finished MP3. `voice`: model, speaker, pace and so on."""
        data = self._post("/text-to-speech", {
            "text": text, "language_code": f"{language}-IN", "speech_sample_rate": RATE,
            "output_audio_codec": "mp3", **voice})
        return base64.b64decode(data["audios"][0])

    def speak_stream(self, text: str, language: str, voice: dict) -> Iterator[bytes]:
        """The same as one continuous take, sent while it is still being made.

        Yields raw 16-bit mono samples at RATE."""
        odd = b""
        for data in self._stream("/text-to-speech/stream", {
                "text": text, "language_code": f"{language}-IN", "speech_sample_rate": RATE,
                "output_audio_codec": "linear16", **voice}):
            data = odd + data
            odd = data[len(data) & ~1:]
            if len(data) > 1:
                yield data[:len(data) & ~1]
