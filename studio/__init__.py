"""Owlmanac Studio: fully automatic, zero-cost short-film channels. See README.md."""
import os, json, time, pathlib
ROOT = pathlib.Path(__file__).resolve().parent.parent
WORK = pathlib.Path(os.environ.get("STUDIO_WORK", ROOT / "work"))
T0 = time.time()

def log(*a):
    print(f"[{(time.time() - T0) / 60:6.1f} min]", *a, flush=True)

def save_json(p, obj):
    p = pathlib.Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=1, ensure_ascii=False), encoding="utf-8")

def load_json(p, default=None):
    p = pathlib.Path(p)
    return json.loads(p.read_text(encoding="utf-8-sig")) if p.exists() else default
