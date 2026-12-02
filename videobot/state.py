import json, os

def load(path):
    return json.load(open(path)) if os.path.exists(path) else {}

def save(path, data):
    json.dump(data, open(path, "w"), ensure_ascii=False, indent=2)

def is_done(path, pid):
    return load(path).get(pid, {}).get("status") == "uploaded"

def mark(path, pid, **info):
    d = load(path); d[pid] = {**d.get(pid, {}), **info}; save(path, d)
