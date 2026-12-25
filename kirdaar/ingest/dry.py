"""A stand-in for the API that costs nothing: checks that a run would work, and estimates its price.

Its answers mean nothing. It says that everyone named in a paragraph is there,
and that the first of them speaks.
"""
import json
import re
import threading

from ..meter import PRICES


class Dry:
    def __init__(self):
        self.local = threading.local()

    def _post(self, path: str, body: dict) -> dict:
        size = len(json.dumps(body, ensure_ascii=False)) // 4
        if "messages" in body:
            answer = self._write(body)
            out = {"choices": [{"message": {"content": json.dumps(answer)}, "finish_reason": "stop"}]}
            written = min(body["max_tokens"], {"cast": 6000, "details": 350, "heading": 50, "facts": 350, "voice": 200,
                                               "moment": 450, "spellings": 1800}[body["response_format"]["json_schema"]["name"]])
        else:
            out, written = {"answers": {k: self._judge(body["state"], q) for k, q in body["questions"].items()}}, 0
        price = PRICES[body["model"]]
        self.local.calls.append({"tokens": size, "out": written, "seconds": 0,
                                 "rupees": (size * price[0] + written * price[2]) / 1e6})
        return out

    def _judge(self, state, q):
        n = re.search(r"\[(\d+)\]", q.get("instructions", ""))
        text = next((l for l in str(state).split("\n") if n and l.startswith(n.group(0))), "")
        if q["type"] == "noul":
            who = re.search(r"is (.+?)(?: \(also| bodily)", q["instructions"])
            return {"type": "noul", "noul": 0.95 if who and who.group(1) in text else 0.05}
        options = list(q["criteria"])
        if "speaks" in q.get("instructions", "") and "“" in text:  # the first person named speaks
            options.sort(key=lambda o: q["criteria"][o].split(" (")[0] not in text)
        return {"type": "choice", "probabilities": {o: 0.9 if i == 0 else 0.1 / max(1, len(options) - 1)
                                                    for i, o in enumerate(options)}}

    def _write(self, body):
        form = body["response_format"]["json_schema"]
        if form["name"] == "cast":
            names = re.findall(r"^- (.+?) \((\d+), ch\. \d+\)", body["messages"][-1]["content"], re.M)
            return {"people": [{"full": n, "names": [n], "described": [], "gender": "man", "changed": []}
                               for n, count in names if int(count) >= 8]}

        def fill(s):
            return ({k: fill(v) for k, v in s["properties"].items()} if s["type"] == "object" else
                    {"array": [], "string": "", "integer": 1, "boolean": False}[s["type"]])
        return fill(form["schema"])
