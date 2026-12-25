"""Cached questions to the two models. A finished answer is never paid for twice."""
import hashlib
import json
from pathlib import Path


class Ask:
    def __init__(self, client, folder: Path):
        self.client, self.folder = client, folder
        self.used: list[dict] = []  # what each answer cost when it was first asked

    def _cached(self, stage: str, name: str, body: dict, path: str, pick):
        key = hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:10]
        file = self.folder / stage / f"{name}-{key}.json"
        if not file.exists():
            if self.client is None:
                raise RuntimeError(f"{file} is not cached, and there is no client")
            calls = self.client.local.calls = []
            answer = pick(self.client._post(path, body))
            file.parent.mkdir(parents=True, exist_ok=True)
            cost = calls[-1] if calls else {}
            file.write_text(json.dumps({"stage": stage, "cost": cost, "answer": answer},
                                       ensure_ascii=False, indent=1), "utf-8")
        saved = json.loads(file.read_text("utf-8"))
        self.used.append({"stage": stage, **saved["cost"]})
        return saved["answer"]

    def json(self, stage: str, name: str, system: str, user: str, schema: dict,
             effort: str = "low", max_tokens: int = 12000) -> dict:
        """Ask 105B for JSON. If reasoning eats the whole budget, ask again without it."""
        def pick(data):
            choice = data["choices"][0]
            return json.loads(choice["message"]["content"] or "")

        for level in dict.fromkeys([effort, "none"]):
            body = {"model": "sarvam-105b", "max_tokens": max_tokens, "reasoning_effort": level,
                    "temperature": 0.2,
                    "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                    "response_format": {"type": "json_schema", "json_schema": {
                        "name": stage, "strict": True, "schema": schema}}}
            try:
                return self._cached(stage, name, body, "/v2/chat/completions", pick)
            except (json.JSONDecodeError, KeyError) as e:
                error = e
        raise ValueError(f"{stage} {name}: no usable JSON ({error})")

    def judge(self, stage: str, name: str, state, questions: dict[str, dict | str], batch: int = 40) -> dict:
        """Ask Prism. A string is a yes/no question and gives P(yes); a dict of options gives
        the probability of each."""
        answers, items = {}, list(questions.items())
        for i in range(0, len(items), batch):
            body = {"model": "sarvam-prism", "state": state, "questions": {
                k: {"type": "noul", "instructions": q} if isinstance(q, str) else
                   {"type": "choice", "instructions": q["ask"], "criteria": q["options"]}
                for k, q in items[i:i + batch]}}
            answers |= self._cached(stage, name, body, "/v2/systemone", lambda data: {
                k: round(a["noul"], 3) if a["type"] == "noul" else
                   {o: round(p, 3) for o, p in a["probabilities"].items()}
                for k, a in data["answers"].items()})
        return answers


def obj(**fields) -> dict:
    """A strict JSON schema object."""
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def many(item: dict) -> dict:
    return {"type": "array", "items": item}


TEXT, NUMBER, YES = {"type": "string"}, {"type": "integer"}, {"type": "boolean"}
