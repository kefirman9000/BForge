"""Settings and the job queue, saved in the user's app-data folder."""
import json
import os
import uuid

DEFAULTS = {
    "author": "",
    "output_dir": os.path.join(os.path.expanduser("~"), "Documents", "BookForge"),
    "ollama_url": "http://localhost:11434",
    "ollama_model": "",
    "temperature": 0.8,
    "num_ctx": 8192,
}


def app_dir():
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    d = os.path.join(base, "BookForge")
    os.makedirs(d, exist_ok=True)
    return d


def _read(name, default):
    p = os.path.join(app_dir(), name)
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _write(name, data):
    p = os.path.join(app_dir(), name)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, p)


def load_settings():
    s = dict(DEFAULTS)
    s.update(_read("settings.json", {}))
    return s


def save_settings(s):
    _write("settings.json", s)


def load_queue():
    q = _read("queue.json", [])
    for j in q:
        if j.get("status") == "running":
            j["status"] = "pending"  # resumes (novels continue from their saved chapters)
    return q


def save_queue(q):
    _write("queue.json", q)


def new_job(spec):
    return {"id": uuid.uuid4().hex[:10], "spec": spec, "status": "pending", "progress": 0.0, "message": "",
            "out": ""}
