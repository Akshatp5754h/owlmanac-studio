"""GPU part: stills (FLUX.2 klein) -> automatic still choice (CPU) -> filming in parallel:
speech/quiet shots with LTX-2.5 (picture + sound), action shots with Wan 2.2 (picture only)."""
import random, pathlib, re
from . import ROOT, log, save_json
from . import kaggle
from .pick import best_still, best_pair, best_takes, start_crop

SAME = "Every face stays exactly the same person throughout, realistic skin, anatomically correct hands."
SAME_HOST = "It stays exactly the same bird throughout, natural feathers, realistic bird anatomy."
# (stills, LTX, Wan) sizes per film shape; 9:16 is a YouTube Short
SIZES = {"16:9": ((1280, 704), (1280, 704), (832, 464)), "9:16": ((704, 1280), (704, 1280), (464, 832))}
TAKES = 3

def _frames_ltx(sec): return max(25, min(97, round(sec * 24 / 8) * 8 + 1))      # 8k+1 at 24 fps
def _frames_wan(sec): return max(33, min(81, round(sec * 16 / 4) * 4 + 1))      # 4k+1 at 16 fps

def ltx_move(s, host=None):
    """LTX prompt in the order that worked by hand: picture (with the spoken words and lip movement), SAME, then Audio last.
    The Audio part must end the prompt: LTX speaks text that follows the line (run #4 said 'Every face stays exactly the same person')."""
    mv = s["move"]; i = mv.find("Audio:")
    pic, audio = (mv[:i], mv[i + 6:]) if i >= 0 else (mv, "")
    pic, audio = pic.strip(), audio.strip(" .")
    line = (s.get("line") or "").strip().strip('"')
    if host and s["kind"] == "speech" and line:              # the owl: wording proven in the owl test (4 of 4 takes said the full line)
        return (f"Live-action close-up of a real great horned owl. The owl looks into the camera and speaks in {host['voice']}: \"{line}\" "
                f"Its beak opens and closes in time with each word, its throat feathers move, then it blinks slowly. The camera is almost still. "
                f"{SAME_HOST} Audio: its clear voice, quiet natural sound of the place. No music.")
    if s["kind"] == "speech" and line:
        if f'"{line}"'.lower() not in pic.lower():
            parts = re.split(r"[,.;:]", re.sub(r'"[^"]*"', "", audio))
            voice = next((p.strip() for p in parts if "voice" in p.lower()), "")[:60]   # e.g. "his rough low voice"
            pic += f' Right at the start the speaker says aloud{", in " + voice if voice else ""}: "{line}"'
        pic += " Clear natural lip movement for each word, then the mouth closes."
        # Run #5: LTX read the LLM's voice description aloud ("Audio, a deep strained voice 30s old"). The voice is described in
        # the picture part ("says in a ... voice"), so the Audio part for speech is fixed, short and wordless.
        audio = "Only that one spoken line, quiet natural room sound. No music."
    else:
        audio = f"{audio + '. ' if audio else ''}No speech, no music."
    return f"{pic} {SAME_HOST if host else SAME} Audio: {audio}"

def calm(end):
    """The first story shot. It starts INSIDE the picture of the second one (a slightly tighter view) and the camera glides back a little.
    Until run #9 it started on a tiny detail and pulled back about 7 times in 4 s: Wan had to invent nearly everything on the way, so things
    morphed, and the user said viewers would scroll away (2026-12-23)."""
    what = re.sub(r"^\s*[\w ]*\b(shot|view)( in the same place)?\s*:\s*", "", end["still"], flags=re.I).strip(); what = what[:1].upper() + what[1:]
    return (f"One calm continuous live-action shot without a cut. The camera glides back very slowly and steadily. {what} "
            "Everybody stays in place with small natural movements: they breathe, blink and look at each other or at what is happening. "
            "The same people, faces, clothes and things throughout, nothing appears or changes shape.")

def link(first, last):
    """One locked shot from the last frame of the first scene to the picture of the second (user, 2026-12-23: connect the scenes, no owl in between)."""
    t = lambda x: re.sub(r"^[\w ]*\b(shot|view)[\w ]*:\s*", "", x, flags=re.I).strip().rstrip("."); up = lambda x: x[:1].upper() + x[1:]
    return (f"One continuous live-action shot, the camera is locked and never moves. {up(t(first['still']))}. Then {last['link']}, and for a moment it hides everybody and the whole picture completely. "
            f"When it is gone, the picture shows a later moment: {t(last['later'])}. {last['act']} Realistic, natural movement.")

def scene(plan, key, prefix):
    look = plan["look"] + ", photorealistic live-action film still, natural skin texture, subtle film grain, realistic, not an illustration, not CGI"
    refs = {c: f"Neutral character portrait, head and shoulders, facing camera, plain dark backdrop, soft key light. {d}. Photorealistic, natural skin texture, 85mm lens."
            for c, d in plan["characters"].items()}
    shots = []; first = None; owl_seed = random.randint(1, 10**6); host = plan.get("host"); st, lx, wn = SIZES[plan.get("aspect", "16:9")]
    for s in plan["shots"]:
        hs = host if host and s.get("characters") == [host["id"]] else None
        mv = s["move"] if s["kind"] == "action" else ltx_move(s, hs)
        shots.append({"name": s["name"], "kind": s["kind"], "refs": s.get("faces", s.get("characters", [])), "seed": random.randint(1, 10**6),
                      "frames": _frames_ltx(s["seconds"]), "wan_frames": _frames_wan(s["seconds"]), "steps": 4,
                      "size": st, "ltx_size": lx, "wan_size": wn, "host": bool(hs), "ends_on": s.get("ends_on"), "show": s.get("show", s["seconds"]),
                      "still": f"{s['still']} {look}", "move": mv, "line": s.get("line", ""), "seconds": s["seconds"], "people": s.get("people", len(s.get("characters", [])))})
        if hs:                                                 # every owl shot starts from the same picture and seed: same bird, same place, closest voice
            shots[-1]["seed"] = owl_seed
            if first: shots[-1]["still"] = ""; shots[-1]["same_as"] = first
            else: first = s["name"]
    for s, o in zip(shots, plan["shots"]):
        if o.get("from_take"):                                 # drawn from the first scene's picture, filmed from the first scene's last frame
            s["after"] = s["from_take"] = o["from_take"]; s["ends_on"] = s["name"]; s["fx"] = o.get("fx"); s["wan_frames"] = 57; s["move"] = link(next(x for x in plan["shots"] if x["name"] == o["from_take"]), o)
        elif s.get("ends_on"):                                   # no picture of its own: film.make cuts its start out of the picture it ends on
            e = next(x for x in plan["shots"] if x["name"] == s["ends_on"]); s["still"] = ""; s["move"] = calm(e); s["crop"] = [0.12, 0.08, 0.76]
    imgs = {h["id"]: h["image"] for h in [plan.get("host")] if h and h.get("image")}   # brand owl picture, not a drawn one
    return {"key": key, "prefix": prefix, "takes": TAKES, "aspect": plan.get("aspect", "16:9"), "refs": refs, "ref_images": imgs, "shots": shots, "pick": {}}

def make(plan, key, prefix, work):
    """Returns {shot_name: [take files]} and the stills folder, or raises."""
    work = pathlib.Path(work); cfg = scene(plan, key, prefix); save_json(work / "scene.json", cfg)
    if not kaggle.push("stills.py", work / "scene.json"): raise RuntimeError("stills push failed (GPU quota?)")
    st = kaggle.wait([f"{prefix}-stills-{key}"], limit_min=60)
    files, _ = kaggle.fetch(f"{prefix}-stills-{key}", work / "stills", (".png",))
    if not any("still_" in f.name for f in files): raise RuntimeError(f"no stills ({st})")
    for b in cfg["shots"]:
        if b.get("after"): a = next(s for s in cfg["shots"] if s["name"] == b["after"]); cfg["pick"].update(best_pair(work / "stills", a["name"], b["name"], a["refs"], b["refs"], a["people"], b["people"]))
    for s in sorted(cfg["shots"], key=lambda s: bool(s.get("crop"))):      # a shot that starts inside another picture comes after it
        if s["name"] in cfg["pick"]: continue
        if s.get("crop"): e = cfg["pick"][s["name"]] = cfg["pick"][s["ends_on"]]; s["crop"] = start_crop(work / "stills" / e); log("starts inside", e, s["crop"])
        elif s.get("same_as"): cfg["pick"][s["name"]] = cfg["pick"][s["same_as"]]
        else: cfg["pick"][s["name"]] = best_still(work / "stills", s["name"], [] if s["host"] else s["refs"], None if s["host"] else s["people"])
    arrival(cfg, work); save_json(work / "scene.json", cfg)
    late = [s for s in cfg["shots"] if s.get("from_take")]; takes = shoot(cfg, [s for s in cfg["shots"] if s not in late], key, prefix, work)
    for s in late: takes.update(follow(cfg, s, takes, key, prefix, work))
    save_json(work / "scene.json", cfg); return cfg, takes

def follow(cfg, s, takes, key, prefix, work):
    """Films the link after the first scene, because it carries on from the last frame of the take that was chosen."""
    a = next(x for x in cfg["shots"] if x["name"] == s["from_take"]); tag = ""
    ok = best_takes(dict(cfg, shots=[a]), takes)
    if a["name"] not in ok: tag = "q"; takes[a["name"]] = shoot(cfg, [dict(a, seed=random.randint(1, 10**6))], key, prefix, work, tag)[a["name"]]; ok = best_takes(dict(cfg, shots=[a]), takes)
    if a["name"] not in ok: log("no good take of", a["name"], "- the link starts from the first one"); ok = {a["name"]: (takes[a["name"]][0], {})}
    f = pathlib.Path(ok[a["name"]][0]); takes[a["name"]] = [f]     # the edit must use this take, the link starts on its last frame
    s["start_frame"] = [f.name, a["frames"] - 1]; cfg["from"] = [f"{kaggle.USER}/{prefix}-perform-{key}{tag}"]; log("link starts from", f.name)
    return shoot(dict(cfg, takes=cfg["takes"] + 1), [s], key, prefix, work)      # 4 takes, two per GPU

def shoot(cfg, shots, key, prefix, work, tag=""):
    """Films the given shots (LTX for speech/quiet, Wan for action) in parallel; tag makes a separate retake run."""
    work = pathlib.Path(work); runkey = key + tag; src = [f"{kaggle.USER}/{prefix}-stills-{key}"] + (cfg.get("from") or [] if any(s.get("from_take") for s in shots) else [])
    talk = [s for s in shots if s["kind"] != "action"]; act = [s for s in shots if s["kind"] == "action"]
    jobs = []
    for group, script, name, slug in ((talk, "perform.py", "ltx", "perform"), (act, "perform_wan.py", "wan", "wan")):
        if not group: continue
        c = dict(cfg, key=runkey, stills_from=src, shots=group, pick={n: cfg["pick"][n] for s in group for n in (s["name"], s.get("ends_on")) if n})
        save_json(work / f"{name}{tag}.json", c)
        if kaggle.push(script, work / f"{name}{tag}.json"): jobs.append(f"{prefix}-{slug}-{runkey}")
    if len(jobs) < (bool(talk) + bool(act)): raise RuntimeError("filming push failed (GPU quota?)")
    kaggle.wait(jobs, limit_min=240)
    takes = {}
    for j in jobs:
        files, text = kaggle.fetch(j, work / f"takes{tag}")
        for f in files:
            if f.suffix == ".mp4" and "_t" in f.stem:
                takes.setdefault(f.stem.split("_t")[0], []).append(f)
    log("takes", {k: len(v) for k, v in takes.items()}); return takes

def arrival(cfg, work):
    """Tells the take check which picture each camera move has to arrive at."""
    for s in cfg["shots"]:
        if s.get("ends_on") and not s.get("from_take"): s["target"] = str(pathlib.Path(work) / "stills" / cfg["pick"][s["ends_on"]])

def retake(cfg, names, key, prefix, work):
    """One more round for shots that failed the gate: new seeds, same stills."""
    shots = [dict(s, seed=random.randint(1, 10**6)) for s in cfg["shots"] if s["name"] in names]
    return shoot(cfg, shots, key, prefix, work, tag="r")
