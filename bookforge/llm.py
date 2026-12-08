"""Small Ollama client (no extra dependencies) plus JSON helpers."""
import json
import re
import urllib.error
import urllib.request


class LLMError(RuntimeError):
    pass


class Cancelled(Exception):
    pass


class Ollama:
    def __init__(self, url="http://localhost:11434", model="llama3.1:8b", temperature=0.8, num_ctx=8192,
                 cancel=None, on_token=None):
        self.url = url.rstrip("/")
        self.model = model
        self.temperature = temperature
        self.num_ctx = num_ctx
        self.cancel = cancel or (lambda: False)
        self.on_token = on_token
        self.calls = 0

    # ---------------------------------------------------------------
    def _post(self, path, payload, stream=False, timeout=600):
        req = urllib.request.Request(self.url + path, data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            return urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="ignore")[:300]
            raise LLMError(f"Ollama error {e.code}: {body}") from None
        except urllib.error.URLError as e:
            raise LLMError(f"Can't reach Ollama at {self.url} ({e.reason}). Is Ollama running?") from None

    def models(self):
        try:
            with urllib.request.urlopen(self.url + "/api/tags", timeout=4) as r:
                return [m["name"] for m in json.load(r).get("models", [])]
        except Exception:
            return None

    def available(self):
        return self.models() is not None

    def chat(self, system, prompt, json_mode=False, max_tokens=None, temperature=None):
        self.calls += 1
        msgs = []
        if system:
            msgs.append({"role": "system", "content": system})
        msgs.append({"role": "user", "content": prompt})
        opts = {"temperature": self.temperature if temperature is None else temperature,
                "num_ctx": self.num_ctx}
        if max_tokens:
            opts["num_predict"] = max_tokens
        payload = {"model": self.model, "messages": msgs, "stream": True, "options": opts}
        if json_mode:
            payload["format"] = "json"
        out = []
        with self._post("/api/chat", payload, stream=True) as r:
            for raw in r:
                if self.cancel():
                    raise Cancelled()
                if not raw.strip():
                    continue
                msg = json.loads(raw)
                if msg.get("error"):
                    raise LLMError(msg["error"])
                tok = msg.get("message", {}).get("content", "")
                if tok:
                    out.append(tok)
                    if self.on_token:
                        self.on_token(tok)
                if msg.get("done"):
                    break
        return "".join(out)

    def json(self, system, prompt, retries=2, temperature=None):
        last = ""
        for _ in range(retries + 1):
            last = self.chat(system, prompt, json_mode=True, temperature=temperature)
            data = parse_json(last)
            if data is not None:
                return data
        raise LLMError("The model did not return valid JSON. Try a bigger model.\n" + last[:300])


def parse_json(text):
    try:
        return json.loads(text)
    except Exception:
        pass
    m = re.search(r"(\{.*\}|\[.*\])", text, re.S)
    if m:
        try:
            return json.loads(m.group(1))
        except Exception:
            return None
    return None


class FakeLLM:
    """Offline stand-in used by --selftest and when Ollama isn't running for
    non-fiction listing text."""
    model = "fake"

    def __init__(self, *a, **k):
        self.i = 0
        self.calls = 0

    def available(self):
        return True

    def chat(self, system, prompt, json_mode=False, **k):
        self.i += 1
        self.calls += 1
        if json_mode:
            return json.dumps(self._json_for(prompt))
        para = ("The rain had not stopped for three days, and Mara had stopped counting the drips from the "
                "ceiling. She pulled the letter from her coat again and read the last line twice. \"Come to the "
                "lighthouse before the tide turns,\" it said, in handwriting she had not seen in ten years. ")
        return "\n\n".join([para] * 6)

    def json(self, system, prompt, **k):
        self.calls += 1
        return self._json_for(prompt)

    def _json_for(self, prompt):
        p = prompt.lower()
        if "outline" in p:
            return {"chapters": [{"title": f"Chapter title {i}", "summary": "Something happens.",
                                  "beats": ["a", "b", "c"]} for i in range(1, 4)]}
        if "story bible" in p:
            return {"title": "The Lighthouse Letter", "subtitle": "A Novel", "logline": "A woman returns home.",
                    "setting": "A coastal town", "themes": ["family"], "style": "warm, atmospheric",
                    "characters": [{"name": "Mara", "role": "protagonist", "description": "a stubborn archivist"}]}
        if "summar" in p:
            return {"summary": "Mara gets the letter and goes home."}
        if "listing" in p:
            return {"title": "Sample", "subtitle": "Sample subtitle", "description": "A sample description.",
                    "keywords": ["sample"] * 7, "categories": ["Sample"], "etsy_title": "Sample",
                    "etsy_tags": ["sample"] * 13, "etsy_description": "Sample"}
        if "quotes" in p:
            return {"quotes": ["Bloom where you are planted", "Small steps every day", "Be kind to your mind"]}
        if "words" in p:
            return {"puzzles": [{"theme": "Garden", "words": "rose tulip daisy lily seed soil spade rake".split()}]}
        if "ideas" in p:
            return {"ideas": [{"title": "Calm Mandalas", "subtitle": "Relaxing designs", "theme": "mandala",
                               "notes": ""}]}
        return {}
