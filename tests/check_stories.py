"""Second opinion on the hand-written stories: the writer AI checks every line and description against the article, and says what a stranger understands.
python tests/check_stories.py [part] [parts]   (GitHub: .github/workflows/stories.yml, results on the branch "bench")"""
import sys, re, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from studio import ROOT, load_json, write, research, llm
part, parts = (int(x) for x in (sys.argv[1:3] or (0, 1))); wrong = n = 0
def passages(text, about, room=6000):
    """The start of the article and the paragraphs that share the most words with the story."""
    P = [p for p in re.split(r"\n+", text) if len(p) > 60]; w = write.research._words(about); keep = set(range(min(2, len(P)))); size = sum(len(P[i]) for i in keep)
    for i in sorted(range(len(P)), key=lambda i: -len(w & research._words(P[i])) / (len(P[i]) + 400) ** 0.3):
        if i not in keep and size + len(P[i]) <= room: keep.add(i); size += len(P[i])
    return "\n".join(P[i] for i in sorted(keep))[:6400]
for f in sorted((ROOT / "stories").glob("*.json")):
    for s in load_json(f)[part::parts]:
        try:
            name, text = research.wiki_page(s["event"], chars=200000)
            if not name: print("NO ARTICLE", s["event"], flush=True); wrong += 1; continue
            src = [{"title": name, "url": "", "text": passages(text, " ".join(s["lines"]) + " " + s["about"])}]
            st = [s["title"], *s["lines"], *[x for x in re.split(r"(?<=[.!?])\s+", s["about"]) if x]]
            for x, (v, ev) in zip(st, write.check(st, src, s["about"])):
                n += 1; bad = v in ("contradicted", "invented"); wrong += bad
                print("DOUBT" if bad else "fine ", s["event"], "|", v, "|", x, "|", ev, flush=True)
            print("CLEAR" if write.clear([tuple(s["lines"])])[0] else "UNCLEAR", s["event"], "|", " / ".join(s["lines"]), flush=True)
        except Exception as e: print("ERROR", s["event"], repr(e)[:200], flush=True)
print("STORIES:", n, "statements,", wrong, "doubts"); llm.stop()
