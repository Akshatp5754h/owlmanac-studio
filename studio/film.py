"""GPU part: stills (FLUX.2 klein) -> automatic still choice (CPU) -> filming in parallel:
speech/quiet shots with LTX-2.5 (picture + sound), action shots with Wan 2.2 (picture only)."""
import random, pathlib
from . import ROOT, log, save_json
from . import kaggle
from .pick import best_still

SAME = "Every face stays exactly the same person throughout, realistic skin, anatomically correct hands."
TAKES = 3

def _frames_ltx(sec): return max(25, min(97, round(sec * 24 / 8) * 8 + 1))      # 8k+1 at 24 fps
def _frames_wan(sec): return max(33, min(81, round(sec * 16 / 4) * 4 + 1))      # 4k+1 at 16 fps

def scene(plan, key, prefix):
    look = plan["look"] + ", photorealistic live-action film still, natural skin texture, subtle film grain, realistic, not an illustration, not CGI"
    refs = {c: f"Neutral character portrait, head and shoulders, facing camera, plain dark backdrop, soft key light. {d}. Photorealistic, natural skin texture, 85mm lens."
            for c, d in plan["characters"].items()}
    shots = []
    for s in plan["shots"]:
        mv = s["move"] if s["kind"] == "action" else f"{s['move']} {SAME}"
        shots.append({"name": s["name"], "kind": s["kind"], "refs": s.get("characters", []), "seed": random.randint(1, 10**6),
                      "frames": _frames_ltx(s["seconds"]), "wan_frames": _frames_wan(s["seconds"]), "steps": 4,
                      "still": f"{s['still']} {look}", "move": mv, "line": s.get("line", ""), "seconds": s["seconds"]})
    return {"key": key, "prefix": prefix, "takes": TAKES, "refs": refs, "shots": shots, "pick": {}}

def make(plan, key, prefix, work):
    """Returns {shot_name: [take files]} and the stills folder, or raises."""
    work = pathlib.Path(work); cfg = scene(plan, key, prefix); save_json(work / "scene.json", cfg)
    if not kaggle.push("stills.py", work / "scene.json"): raise RuntimeError("stills push failed (GPU quota?)")
    st = kaggle.wait([f"{prefix}-stills-{key}"], limit_min=60)
    files, _ = kaggle.fetch(f"{prefix}-stills-{key}", work / "stills", (".png",))
    if not any("still_" in f.name for f in files): raise RuntimeError(f"no stills ({st})")
    for s in cfg["shots"]:
        cfg["pick"][s["name"]] = best_still(work / "stills", s["name"], s["refs"])
    talk = [s for s in cfg["shots"] if s["kind"] != "action"]; act = [s for s in cfg["shots"] if s["kind"] == "action"]
    jobs = []
    if talk:
        c = dict(cfg, shots=talk, pick={s["name"]: cfg["pick"][s["name"]] for s in talk}); save_json(work / "ltx.json", c)
        if kaggle.push("perform.py", work / "ltx.json"): jobs.append(f"{prefix}-perform-{key}")
    if act:
        c = dict(cfg, shots=act, pick={s["name"]: cfg["pick"][s["name"]] for s in act}); save_json(work / "wan.json", c)
        if kaggle.push("perform_wan.py", work / "wan.json"): jobs.append(f"{prefix}-wan-{key}")
    if len(jobs) < (bool(talk) + bool(act)): raise RuntimeError("filming push failed (GPU quota?)")
    kaggle.wait(jobs, limit_min=240)
    takes = {}
    for j in jobs:
        files, text = kaggle.fetch(j, work / "takes")
        for f in files:
            if f.suffix == ".mp4" and "_t" in f.stem:
                takes.setdefault(f.stem.split("_t")[0], []).append(f)
    save_json(work / "scene.json", cfg)
    log("takes", {k: len(v) for k, v in takes.items()}); return cfg, takes
