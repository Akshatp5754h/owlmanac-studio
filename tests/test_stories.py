"""Checks every story of the stock without any AI: form of the lines, the camera move, the whole filming plan. python tests/test_stories.py"""
import sys, re, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from studio import ROOT, load_json, stories, film, write
bad = 0
for f in sorted((ROOT / "stories").glob("*.json")):
    ch = load_json(ROOT / "channels" / f.name); S = load_json(f); seen = set()
    for s in S:
        why = []
        if s["event"] in seen: why.append("told twice")
        seen.add(s["event"])
        if len(s["title"]) > 60: why.append(f"title has {len(s['title'])} letters")
        if any(re.search(r"\d", x) or x[-1] not in ".!?" for x in s["lines"]): why.append("a line has digits or no full stop")
        if re.match(r"(He|She|They|It)\b", s["lines"][0]): why.append("the first line does not say who")
        text = " ".join([s[k] for k in ("owl", "look", "detail", "travel", "scene", "act", "sound")] + list(s["who"].values()))
        w = re.search(r"\b(blood|scar|wound\w*|tattoo|swastika|sign|text|letters|newspaper|photograph of|corpse|gore)\b", text, re.I)
        if w: why.append(f"the pictures say '{w[0]}'")
        if '"' in text or "Audio" in text: why.append("quote marks or Audio in the pictures")
        try:
            p, src = stories.plan(ch, s); cfg = film.scene(p, "test", "owlmanac")
            if round(sum(x["show"] for x in p["shots"]), 1) != ch["length_s"]: why.append("wrong length")
            if [x["kind"] for x in cfg["shots"]] != ["speech", "action", "speech", "quiet", "speech"]: why.append("wrong kinds")
            if not write.description(ch, p, src).count(src[0]["url"]): why.append("no source in the description")
        except Exception as e: why.append(repr(e)[:200])
        if why: bad += 1; print("BAD ", s["event"], "|", "; ".join(why))
    print(f.name, len(S), "stories,", bad, "with faults")
sys.exit(bool(bad))
