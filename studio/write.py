"""Topic -> niche guard -> research -> script (shot list) -> fact check -> title/description.
All steps use the free text AI chain in llm.py. A failed guard or fact check means no video."""
import random
from . import log
from .llm import ask_json
from . import research

FILM_RULES = """Rules for shots (learned the hard way, follow exactly):
- 3 or 4 shots, total {length} seconds, each shot 2.0-3.5 s. ONE simple action per shot. No crowded directions.
- kind "speech": a close-up of ONE speaker who says one short line (max 8 words) that starts immediately. Describe the voice (age, tone).
  Never put two speakers' lines in one shot. Give each speaker their own close-up.
- kind "action": a body movement (run, jump, fall, fight, wave hits). Frame so the face is not tiny during big moves; keep it to one movement.
- kind "quiet": a reaction, a look, hands at work, landscape. Small movement, may have no speech.
- Two people may share a shot only if neither turns much. No readable signs or text in the frame (they come out as fake letters).
- Every person is a defined character with a fixed look and costume, re-used in every shot they appear in.
  No scars, wounds, tattoos, face paint or markings on skin (the image model draws them as odd symbols).
- Hook in the first second: the first shot must already be intense or intriguing. End on an emotional beat.
- "still": a photographic description of the first frame (who, where, pose, light, lens). "move": what happens over the shot, camera behaviour, and
  "Audio: ..." with the sounds and the exact spoken line in double quotes for speech shots.
"""

def ideas(ch, history, n=8):
    past = "\n".join(f"- {h['title']} ({h.get('views', '?')} views)" for h in history[-25:]) or "none yet"
    trend = research.youtube_top(ch["niche"][:80])
    trend_txt = "\n".join(f"- {t['title']} ({t['views']} views)" for t in trend[:12]) or "not available"
    r = ask_json("You are the showrunner of a YouTube channel that makes photoreal AI short films. You pick ideas that can go viral.",
        f"""Channel niche: {ch['niche']}
Must: {ch.get('must')}
Never: {ch.get('never')}
Our past videos and their views (learn what works, never repeat a story):
{past}
What gets views in this niche on YouTube this month:
{trend_txt}
Propose {n} new film ideas of {ch.get('length_s', 10)} seconds each. Each: a gripping single moment, one emotion, visually spectacular, filmable with 1-2 characters.
JSON: {{"ideas": [{{"title": "...", "logline": "...", "why_viral": "...", "search_terms": ["..."]}}]}}""", temp=0.9)
    return r.get("ideas", [])

def guard(ch, idea):
    """Niche guard: strict yes/no. Off-niche ideas never get made."""
    r = ask_json("You check that a video idea fits a YouTube channel's niche. Be strict.",
        f"""Niche: {ch['niche']}\nNever allowed: {ch.get('never')}\nIdea: {idea['title']}: {idea['logline']}
JSON: {{"fits": true or false, "reason": "..."}}""", temp=0.0)
    log("guard", idea["title"], r.get("fits"), r.get("reason", "")[:120]); return bool(r.get("fits"))

def script(ch, idea, sources, problem=None):
    src = "\n\n".join(f"[S{i + 1}] {s['title']} ({s['url']})\n{s['text'][:3500]}" for i, s in enumerate(sources)) or "none"
    facts = ch.get("research") == "facts"
    rule = ("Only show events, names and details that the SOURCES support. Where sources disagree, follow the oldest primary text. "
            "Cite the source ids you used." if facts else "This is an original story: no real people, no factual claims.")
    h = ch.get("host")
    if h:   # the channel's mascot: the same brand owl opens every film and speaks the hook
        rule += (f"\nThe channel host is character \"{h['id']}\": {h['look']}. It is in shot s1 and in no other shot, alone (characters: [\"{h['id']}\"]), "
                 f"kind \"speech\", 3 seconds, a close-up ({h.get('role', 'it looks into the camera')}). Its line is the hook of the whole film: 5 to 9 plain words that make "
                 f"people need to see what happens next, true according to the sources, never a greeting. The other shots show the event itself.")
    if ch.get("aspect") == "9:16": rule += "\nThe film is VERTICAL (9:16, for phones): every still is a tall portrait framing with the subject large and centred."
    if problem: rule += f"\nYour last version was rejected, fix this: {problem}"
    return ask_json("You are a film director writing a shot list for a photoreal AI short film. " + FILM_RULES.format(length=ch.get("length_s", 10)),
        f"""Channel niche: {ch['niche']}
Must: {ch.get('must')}\nNever: {ch.get('never')}
Idea: {idea['title']}: {idea['logline']}
{rule}
SOURCES:
{src}
JSON: {{"title": "YouTube title, max 60 characters, curiosity hook, no clickbait lies",
 "look": "one line of photographic style for every still (camera, lens, light, colour, era)",
 "characters": {{"id": "full look: age, ethnicity, face, hair, build, exact costume"}},
 "shots": [{{"name": "s1", "kind": "speech|action|quiet", "characters": ["id"], "seconds": 2.5,
   "still": "...", "move": "... Audio: ...", "line": "exact spoken words or empty"}}],
 "description": "2-3 sentences for the YouTube description",
 "used_sources": ["S1"], "tags": ["..."]}}""", temp=0.8)

def factcheck(ch, plan, sources):
    if ch.get("research") != "facts": return True, "story channel"
    src = "\n\n".join(f"[S{i + 1}] {s['title']}\n{s['text'][:3500]}" for i, s in enumerate(sources))
    r = ask_json("You are a strict fact checker for a channel about " + ch["niche"],
        f"""Check this film against the SOURCES. Every shown event, name, relationship and spoken line must be supported or clearly be
dramatisation of a supported event. Nothing may contradict the sources or be off-niche.
FILM: {plan}
SOURCES:\n{src}
JSON: {{"pass": true or false, "problems": ["..."]}}""", temp=0.0)
    log("factcheck", r.get("pass"), r.get("problems")); return bool(r.get("pass")), r.get("problems")

def plan_video(ch, history):
    """Returns (plan, sources) or (None, reason)."""
    for idea in ideas(ch, history):
        if any(idea["title"].lower() == h["title"].lower() for h in history): continue
        if not guard(ch, idea): continue
        sources = research.gather(idea["title"], idea.get("search_terms", [])) if ch.get("research") == "facts" else []
        if ch.get("research") == "facts" and len(sources) < 2: log("too few sources, next idea"); continue
        why = None
        for attempt in range(3):
            plan = script(ch, idea, sources, why)
            plan["aspect"] = ch.get("aspect", "16:9")
            if ch.get("host"):                                   # fixed brand look and picture, never the LLM's
                plan.setdefault("characters", {})[ch["host"]["id"]] = ch["host"]["look"]; plan["host"] = ch["host"]
            ok, why = factcheck(ch, plan, sources)
            bad = _problem(plan)
            if ok and not bad: plan["idea"] = idea; return plan, sources
            why = bad if ok else f"{why}"[:600]; log("script rejected", why)
    return None, "no idea passed the niche guard, research and fact check"

def _problem(p):
    """None if the shot list follows the rules, else what is wrong (sent back to the writer)."""
    sh = p.get("shots") or []; h = (p.get("host") or {}).get("id")
    if h:
        own = [i for i, s in enumerate(sh) if h in s.get("characters", [])]
        if own != [0] or sh[0].get("characters") != [h] or sh[0].get("kind") != "speech" or not sh[0].get("line"):
            return f'shot s1 must be a "speech" shot with only "{h}" in it and a spoken line, and "{h}" must not be in any other shot'
    return None if _valid(p) else "use 3-4 shots of 2.0-3.5 s, 7.5-12.5 s in total; lines of at most 10 words, only in speech shots; every character id defined"

def _valid(p):
    sh = p.get("shots") or []
    if not (2 <= len(sh) <= 5): return False
    chars = p.get("characters") or {}
    ok = all(s.get("kind") in ("speech", "action", "quiet") and all(c in chars for c in s.get("characters", [])) for s in sh)
    ok = ok and all(len((s.get("line") or "").split()) <= 10 for s in sh)                       # a line must fit one short close-up
    ok = ok and all(not s.get("line") or s["kind"] == "speech" for s in sh)
    total = sum(float(s.get("seconds", 0)) for s in sh)
    return ok and 7.5 <= total <= 12.5

def description(ch, plan, sources):
    used = {u.strip("[]") for u in plan.get("used_sources", [])}
    refs = [f"- {s['title']}: {s['url']}" for i, s in enumerate(sources) if f"S{i + 1}" in used or not used]
    d = plan.get("description", "")
    if refs: d += "\n\nSources:\n" + "\n".join(refs)
    d += "\n\nMade with AI (photoreal synthetic video)." + ("\n" + ch["footer"] if ch.get("footer") else "")
    return d[:4900]
