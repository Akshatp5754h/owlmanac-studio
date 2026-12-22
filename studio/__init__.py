"""Owlmanac Studio: fully automatic, zero-cost short-film channels. See README.md."""
import os, json, time, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
WORK = pathlib.Path(os.environ.get("STUDIO_WORK", ROOT / "work"))
T0 = time.time()

def log(*a):
    line = f"[{(time.time() - T0) / 60:6.1f} min] " + " ".join(map(str, a))
    for k, v in os.environ.items():                        # the repo is public: no secret may reach the saved log
        if v and len(v) > 7 and any(w in k for w in ("TOKEN", "KEY", "SECRET")): line = line.replace(v, "***")
    print(line, flush=True)
    if os.environ.get("GITHUB_ACTIONS"):                   # kept with the state, so a run can be read without signing in to GitHub
        p = ROOT / "state" / "last_run.log"; p.parent.mkdir(exist_ok=True)
        with open(p, "a" if getattr(log, "open", False) else "w", encoding="utf-8") as f: f.write(line + "\n")
        log.open = True

def save_json(p, obj):
    p = pathlib.Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=1, ensure_ascii=False), encoding="utf-8")

def load_json(p, default=None):
    p = pathlib.Path(p)
    return json.loads(p.read_text(encoding="utf-8-sig")) if p.exists() else default
