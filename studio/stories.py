"""The stock of finished stories (stories/<channel>.json), filmed before the AI writer is asked. Every line was written by hand and checked against the
Wikipedia article (2026-12-23), because the free writer AI tells true but flat stories and cannot judge them (bench runs 9 to 11).
No AI is needed for these, so a run saves 20 to 50 minutes. When the stock is empty, write.plan_video takes over."""
import re, urllib.parse
from . import ROOT, log, load_json
from .write import _tidy, _shape, _short, _problem

def left(slug, history):
    """The stories that were not filmed yet, in order."""
    p = ROOT / "stories" / f"{slug}.json"; told = {str(x).lower() for h in history for x in (h.get("title"), h.get("event")) if x}
    return [s for s in (load_json(p) if p.exists() else []) if not {s["event"].lower(), s["title"].lower()} & told]

# How the second picture is drawn from the first one: the same place later, the same thing elsewhere, or only the same view.
SAME = {"place": "Exactly the same place and the same camera position as in the reference picture, at a later moment: ",
        "thing": "The same camera position as in the reference picture, and the same main subject in the same spot and the same size, but its surroundings have changed: ",
        "view": "The same camera position, horizon and composition as in the reference picture, but another place: "}

def plan(ch, s):
    """(plan, sources) in the same form as write.plan_video gives them."""
    h = ch["host"]; who = list(s["who"]); perch, rest = s["owl"].split(", ", 1); a, b, c = s["lines"]
    owl = lambda n, line: {"name": n, "kind": "speech", "characters": [h["id"]], "seconds": 2.5, "line": line, "move": "The camera is almost still.",
                           "still": f"Close-up portrait of the owl perched on {perch}, looking straight into the camera, both eyes clearly lit, {rest}, the background softly blurred."}
    p = _tidy({"title": s["title"], "look": s["look"], "characters": {h["id"]: h["look"], **s["who"]}, "connected": True, "description": s["about"], "tags": s["tags"], "used_sources": ["S1"], "shots": [
        owl("s1", a),
        {"name": "s2", "kind": "action", "characters": who, "seconds": 4, "line": "", "still": s["detail"],
         "move": f"One smooth continuous camera move without a cut: {s['travel']}. Only the camera travels, everybody stays in place and moves only a little."},
        owl("s3", b),
        {"name": "s4", "kind": "quiet", "characters": who, "seconds": 2.5, "line": "", "still": s["scene"], "move": f"{s['act']} The camera is still. Audio: {s['sound']}."},
        owl("s5", c)]})
    n = s.get("people", len(who)); L = s.get("later")
    if L:                                                          # linked scenes (user, 2026-12-23): s2 = first scene, s4 = later, and the owl never comes in between
        first = re.sub(r" (in|of) the same (place|room|ship|aeroplane)(?=[ :,])", "", s["scene"]); a, b = p["shots"][1], p["shots"][3]; p["link"] = True
        a.update(still=first, move=f"{s['act']} The camera is still. Audio: {s['sound']}.", people=n)
        b.update(still=SAME[L["same"]] + L["scene"] + ".", later=L["scene"], act=L["act"], move=L["act"], link=L["link"], faces=L["who"], people=L["people"], fx=L.get("fx"))
    p["aspect"] = ch.get("aspect", "16:9"); p["host"] = h; _shape(p, ch.get("length_s", 10))
    if not L: p["shots"][3]["people"] = n                         # how many people the picture should show; 0 = do not count
    p["idea"] = {"title": s["title"], "event": s["event"], "lines": dict(zip(("s1", "s3", "s5"), s["lines"]))}
    why = _problem(p) or _short(p)
    if why: raise ValueError(f"{s['event']}: {why}")
    return p, [{"title": s["event"], "url": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(s["event"].replace(" ", "_")), "text": ""}]

def next_plan(slug, ch, history):
    """The next story of the stock, or None."""
    todo = left(slug, history)
    for s in todo:
        try: r = plan(ch, s); log("story from the stock:", s["title"], "|", len(todo) - 1, "left after this one"); return r
        except Exception as e: log("story skipped:", repr(e)[:200])
    log("the stock of stories is empty, the AI writer takes over"); return None
