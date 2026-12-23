"""Owlmanac Studio main loop. Run by GitHub Actions on a schedule (see .github/workflows/studio.yml).
python run.py [--channel NAME] [--dry]   (--dry: plan and research only, no GPU, no upload)
Per channel: analytics -> ideas -> niche guard -> research -> script -> fact check -> stills -> filming -> take picking
-> frame rate, upscale, edit, captions, thumbnail -> quality gate -> upload (public, AI-disclosed) -> state saved in state/."""
import sys, os, time, json, traceback, datetime, pathlib, random
for _k, _v in json.loads(os.environ.pop("ALL_SECRETS", "{}") or "{}").items():   # GitHub secrets -> environment
    os.environ.setdefault(_k, _v)
from studio import ROOT, WORK, log, save_json, load_json
from studio import write, film, pick, finish, youtube, llm, stories

def channels(only=None):
    for p in sorted((ROOT / "channels").glob("*.json")):
        ch = load_json(p)
        if ch.get("enabled", True) and (only is None or only.lower() in (p.stem.lower(), ch["name"].lower())): yield p.stem, ch

def one_video(slug, ch, state, dry):
    history = state.setdefault("videos", [])
    ready = ROOT / "state" / f"next_plan_{slug}.json"              # a story chosen beforehand is filmed first (once)
    if ready.exists() and not dry: d = load_json(ready); ready.unlink(); plan, sources = d["plan"], d["sources"]; log("using the prepared story")
    else:
        plan, sources = (None if os.environ.get("NO_STOCK") else stories.next_plan(slug, ch, history)) or (None, None)      # NO_STOCK: test the writer
        if plan is None:
            try: plan, sources = write.plan_video(ch, history)
            finally: llm.stop()
    if plan is None: log("no video:", sources); return False
    key = f"{slug[:8]}{datetime.datetime.utcnow():%m%d%H%M}".lower().replace("_", "")
    work = WORK / slug / key; save_json(work / "plan.json", {"plan": plan, "sources": [{k: s[k] for k in ("title", "url")} for s in sources]})
    save_json(ROOT / "state" / "last_plan.json", plan)             # readable without a GitHub login
    log("plan", plan["title"], [s["kind"] for s in plan["shots"]])
    if dry: return True
    cfg, takes = film.make(plan, key, ch.get("prefix", "owlmanac"), work)
    chosen = pick.best_takes(cfg, takes)
    missing = [s["name"] for s in cfg["shots"] if s["name"] not in chosen]
    if missing:                                              # one retake round for failed shots only, before giving up
        log("retake", missing)
        try:
            more = film.retake(cfg, missing, key, ch.get("prefix", "owlmanac"), work)
            got = pick.best_takes(dict(cfg, shots=[s for s in cfg["shots"] if s["name"] in missing]), more)
            chosen.update(got); missing = [m for m in missing if m not in got]
        except Exception as e: log("retake failed", e)
    if missing:                                              # quality gate: never publish a broken shot
        log("QUALITY GATE: no good take for", missing, "- video dropped"); history.append({"title": plan["title"], "event": plan.get("idea", {}).get("event"), "status": "dropped", "key": key}); return False
    raw = finish.edit(cfg, chosen, work, ch.get("length_s", 10))
    final = finish.captions(raw, cfg, work / "final.mp4"); thumb = finish.thumbnail(raw, plan["title"], work / "thumb.jpg")
    desc = write.description(ch, plan, sources)
    if ch.get("upload", False):                              # off until the owner approves this channel's format
        vid = youtube.upload(ch, final, plan["title"], desc, plan.get("tags", []), thumb)
    else: log("upload is off for", ch["name"], "- film kept as a run artifact"); vid = None
    history.append({"title": plan["title"], "event": plan.get("idea", {}).get("event"), "status": "uploaded" if vid else "made", "id": vid, "key": key,
                    "date": datetime.date.today().isoformat(), "kinds": [s["kind"] for s in plan["shots"]]})
    return True

def main():
    a = sys.argv[1:]; only = a[a.index("--channel") + 1] if "--channel" in a else None; dry = "--dry" in a
    failed = []
    for slug, ch in channels(only):
        sp = ROOT / "state" / f"{slug}.json"; state = load_json(sp, {})
        try:
            ids = [v["id"] for v in state.get("videos", []) if v.get("id")]
            try:                                                   # feedback loop: views go back into the idea prompt
                for vid, s in youtube.stats(ch, ids).items():
                    for v in state["videos"]:
                        if v.get("id") == vid: v.update(s)
            except Exception as e: log("statistics skipped:", repr(e)[:200])     # never a reason to stop making films
            for n in range(ch.get("videos_per_run", 1)):
                log(f"=== {ch['name']}: video {n + 1}")
                if not one_video(slug, ch, state, dry): failed.append(slug)
        except Exception:
            log("ERROR in channel", slug, traceback.format_exc()[-2000:])
            failed.append(slug)
        finally:
            save_json(sp, state)
    if failed: sys.exit(1)                                        # GitHub shows the run as failed and emails the owner

if __name__ == "__main__":
    main()
