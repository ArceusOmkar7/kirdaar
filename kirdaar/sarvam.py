"""Small client for the two Sarvam endpoints used so far."""
import os
import random
import time

import httpx

URL = "https://api.sarvam.ai"
RETRY = {429, 500, 502, 503}


class Sarvam:
    def __init__(self, key: str | None = None, transport: httpx.BaseTransport | None = None):
        key = key or os.environ.get("SARVAM_API_KEY")
        if not key:
            raise RuntimeError("SARVAM_API_KEY is not set")
        self.http = httpx.Client(base_url=URL, headers={"api-subscription-key": key},
                                 timeout=90, transport=transport)

    def _post(self, path: str, body: dict) -> dict:
        for attempt in range(5):
            r = self.http.post(path, json=body)
            if r.status_code not in RETRY or attempt == 4:
                break
            time.sleep(2 ** (attempt + 1) + random.random())
        if r.is_error:
            raise RuntimeError(f"Sarvam {path} returned {r.status_code}: {r.text[:300]}")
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

    def yes_no(self, state: dict, questions: dict[str, str]) -> dict[str, float]:
        """Ask Prism yes/no questions; returns the probability of yes for each."""
        data = self._post("/v2/systemone", {
            "model": "sarvam-prism", "state": state,
            "questions": {k: {"type": "noul", "instructions": q} for k, q in questions.items()}})
        return {k: data["answers"][k]["noul"] for k in questions}
