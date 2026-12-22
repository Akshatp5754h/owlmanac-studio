"""Local test of ideas -> niche guard -> research -> script -> fact check, for a story channel and a facts channel."""
import sys, json, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from studio import ROOT, log, load_json, save_json, write
for name in sys.argv[1:] or ["owlmanac", "example_indian_mythology"]:
    ch = load_json(ROOT / "channels" / f"{name}.json")
    # the guard must refuse an off-niche idea
    log("guard test (should be False):", write.guard(ch, {"title": "Scientists discover a new planet", "logline": "NASA finds an Earth-like world."}))
    plan, sources = write.plan_video(ch, [])
    save_json(ROOT / "work" / "test" / f"plan_{name}.json", {"plan": plan, "sources": [s["url"] for s in sources] if plan else sources})
    if plan: log("PLAN", plan["title"], json.dumps(plan["shots"], ensure_ascii=False)[:1500]); log("DESC", write.description(ch, plan, sources))
