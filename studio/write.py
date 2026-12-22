"""Topic -> niche guard -> research -> script (shot list) -> fact check -> title/description.
All steps use our own free text AI (llm.py). A failed guard or fact check means no video."""
import random
from . import log
from .llm import ask_json
from . import research

FILM_RULES = """Rules for shots (learned the hard way, follow exactly):
- {shots} ONE simple action per shot. No crowded directions.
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

TXT, YES = {"type": "string"}, {"type": "boolean"}
def _obj(**k): return {"type": "object", "properties": k, "required": list(k), "additionalProperties": False}
def _arr(x, lo=0, hi=8): return {"type": "array", "items": x, "minItems": lo, "maxItems": hi}
def _script_schema(host):
    shot = _obj(name=TXT, kind={"type": "string", "enum": ["speech", "action", "quiet"]}, characters=_arr(TXT, 0, 3), seconds={"type": "number"}, still=TXT, move=TXT, line=TXT)
    s = _obj(title=TXT, look=TXT, characters={"type": "object", "additionalProperties": TXT}, shots=_arr(shot, 5 if host else 3, 5 if host else 4), description=TXT, used_sources=_arr(TXT, 0, 3), tags=_arr(TXT, 1, 8))
    if host: s["properties"]["connected"] = YES; s["required"].append("connected")
    return s

def ideas(ch, history, n=8):
    past = "\n".join(f"- {h['title']}{' [' + h['event'] + ']' if h.get('event') else ''} ({h.get('views', '?')} views)" for h in history[-60:]) or "none yet"
    trend = research.youtube_top(ch["niche"][:80])
    trend_txt = "\n".join(f"- {t['title']} ({t['views']} views)" for t in trend[:12]) or "not available"
    real = ("Every idea must be ONE real, well-documented event or legend that has its own English Wikipedia article. Prefer surprising, little-known ones over famous ones. "
            "The first search term is the exact title of that article.\n" if ch.get("research") == "facts" else "")
    r = ask_json("You are the showrunner of a YouTube channel that makes photoreal AI short films. You pick ideas that can go viral.",
        f"""Channel niche: {ch['niche']}
Must: {ch.get('must')}
Never: {ch.get('never')}
Our past videos and their views (learn what works, never repeat a story):
{past}
What gets views in this niche on YouTube this month:
{trend_txt}
{real}Propose {n} new film ideas of {ch.get('length_s', 10)} seconds each. Each: a gripping single moment, one emotion, visually spectacular, filmable with 1-2 characters.
JSON: {{"ideas": [{{"title": "...", "logline": "...", "why_viral": "...", "search_terms": ["..."]}}]}}""", temp=0.9, schema=_obj(ideas=_arr(_obj(title=TXT, logline=TXT, why_viral=TXT, search_terms=_arr(TXT, 1, 3)), n, n)))
    return r.get("ideas", [])

def guard(ch, idea_list):
    """Niche guard: strict yes/no for every idea, in one question. Off-niche ideas never get made."""
    r = ask_json("You check that video ideas fit a YouTube channel's niche. Be strict.",
        f"""Niche: {ch['niche']}\nNever allowed: {ch.get('never')}\nIdeas:
""" + "\n".join(f"{i + 1}. {x['title']}: {x['logline']}" for i, x in enumerate(idea_list)) + """
JSON: {"verdicts": [{"idea": 1, "fits": true or false, "reason": "a few words"}]}""", temp=0.0, max_tokens=900,
        schema=_obj(verdicts=_arr(_obj(idea={"type": "integer"}, fits=YES, reason={"type": "string", "maxLength": 120}), len(idea_list), len(idea_list))))
    ok = {v.get("idea"): v for v in r.get("verdicts", []) if isinstance(v, dict)}
    for i, x in enumerate(idea_list): log("guard", x["title"], bool(ok.get(i + 1, {}).get("fits")), str(ok.get(i + 1, {}).get("reason", "no verdict"))[:100])
    return [x for i, x in enumerate(idea_list) if ok.get(i + 1, {}).get("fits") is True]

DESK = "You are the writing desk of a channel that makes short photoreal films. You write shot lists and you check facts strictly."

def _sources(sources):
    """Always first and always identical, so the AI reads it once for all tries and checks of one idea."""
    return "SOURCES:\n" + ("\n\n".join(f"[S{i + 1}] {s['title']} ({s['url']})\n{s['text'][:(4500, 1800, 1200)[min(i, 2)]]}" for i, s in enumerate(sources)) or "none") + "\n\n"

def script(ch, idea, sources, problem=None):
    facts = ch.get("research") == "facts"
    rule = ("Only show events, names and details that the SOURCES support. Where sources disagree, follow the oldest primary text. "
            "Cite the source ids you used." if facts else "This is an original story: no real people, no factual claims.")
    h = ch.get("host")
    if h:   # the channel's mascot: the same brand owl opens every film and speaks the hook
        rule += (f"\nThe channel host is character \"{h['id']}\": {h['look']}. It is the storyteller: it opens and closes the film, and its voice tells the story over the pictures. Write exactly 5 shots in this order:\n"
                 f"s1 owl: kind \"speech\", characters [\"{h['id']}\"], close-up ({h.get('role', 'it looks into the camera')}). It sits in the SAME PLACE, light and weather as the story. Line of 6 to 8 words: the hook, people must need to know what happens next. Never a greeting.\n"
                 f"s2 story: starts on a CLOSE DETAIL of the scene (a hand, an object, a face). No line. characters: the people of the story, never \"{h['id']}\". "
                 f"Its \"still\" is that close detail. Its \"move\" is ONE continuous camera move with no cut that travels from this detail to the picture of s4 (pulls back, rises, or follows the hand or the look) and says what comes into view.\n"
                 f"s3 owl: kind \"speech\". Line of 4 to 6 words: the turn of the story. Normally only its VOICE is heard here, over s2 and s4.\n"
                 f"s4 story: what that camera move reveals: the SAME place at the same moment seen wider, with the detail of s2 still visible in it, same people, clothes and light. Then its most striking moment happens. No line.\n"
                 f"s5 owl again, same place as s1, kind \"speech\". Line of 3 to 5 words: the ending that stays with you.\n"
                 f"Set \"connected\": true when s4 continues the scene of s2. Choose an event where it can. Only if s4 absolutely must be another place or time, set \"connected\": false (then the owl is shown in s3 to bridge them).\n"
                 f"s2 is kind \"action\", s4 is kind \"quiet\". The three lines, read one after another, must tell one clear true story.")
    if ch.get("aspect") == "9:16": rule += "\nThe film is VERTICAL (9:16, for phones): every still is a tall portrait framing with the subject large and centred."
    if problem: rule += f"\nYour last version was rejected, fix this: {problem}"
    return ask_json(DESK, _sources(sources) + "TASK: write the shot list for a photoreal AI short film from the sources above.\n" + FILM_RULES.format(shots="Exactly 5 shots, as described below." if h else f"3 or 4 shots, total {ch.get('length_s', 10)} seconds, each shot 2.0-3.5 s.") +
        f"""Channel niche: {ch['niche']}
Must: {ch.get('must')}\nNever: {ch.get('never')}
Idea: {idea['title']}: {idea['logline']}
{rule}
JSON: {{"title": "YouTube title, max 60 characters, curiosity hook, no clickbait lies",
 "look": "one line of photographic style for every still (camera, lens, light, colour, era)",
 "characters": {{"id": "full look: age, ethnicity, face, hair, build, exact costume"}},
 "shots": [{{"name": "s1", "kind": "speech|action|quiet", "characters": ["id"], "seconds": 2.5,
   "still": "...", "move": "... Audio: ...", "line": "exact spoken words or empty"}}],
{' "connected": true,' if h else ""}
 "description": "2-3 sentences for the YouTube description",
 "used_sources": ["S1"], "tags": ["..."]}}""", temp=0.8, schema=_script_schema(h))

def factcheck(ch, plan, sources):
    if ch.get("research") != "facts": return True, "story channel"
    h = (plan.get("host") or {}).get("id"); sh = plan.get("shots", [])
    film = {"title": plan.get("title"), "description": plan.get("description"), "people": {k: v for k, v in (plan.get("characters") or {}).items() if k != h},
            "narration": [s["line"] for s in sh if s.get("line")], "pictures": [f"{s.get('still')} {s.get('move')}" for s in sh if h not in s.get("characters", [])]}
    r = ask_json(DESK, _sources(sources) + f"""TASK: check this film against the sources above.
FILM: {film}
Fail it if a statement in the title, narration or description, or an event, name, date or relationship, is wrong, contradicts the sources or is not supported by them.
Do NOT fail it for: the narrator (an owl, a fictional storyteller, that is intended), camera, light, weather, faces, clothes, gestures or small staging details the sources do not mention, for shortening the story, or for other words with the same meaning. Only a clear error counts: something the sources say differently, or an invented fact.
JSON: {{"pass": true or false, "problems": ["the wrong statement and what the sources say instead"]}}""", temp=0.0, max_tokens=500,
        schema=_obj(problems=_arr({"type": "string", "maxLength": 260}, 0, 3), **{"pass": YES}))
    log("factcheck", r.get("pass"), r.get("problems")); return r.get("pass") is True, r.get("problems")

def plan_video(ch, history, rounds=2):
    """Returns (plan, sources) or (None, reason). No single bad answer of the AI may end the run: it costs one try, then one idea."""
    told = {str(x).lower() for h in history for x in (h["title"], h.get("event")) if x}; event = lambda x: str((x.get("search_terms") or [x.get("title")])[0])
    for _ in range(rounds):                                      # a second list of ideas if none of the first survives
        try: todo = guard(ch, [x for x in ideas(ch, history) if x.get("title") and x.get("logline") and x["title"].lower() not in told and event(x).lower() not in told])
        except Exception as e: log("no usable ideas:", repr(e)[:150]); continue
        for idea in todo:
            idea["event"] = event(idea); told.add(event(idea).lower())   # one event is told once, whatever the title
            facts = ch.get("research") == "facts"; sources = research.gather(idea["title"], idea.get("search_terms", [])) if facts else []
            if facts and not sources: log("no source, next idea"); continue
            why = None
            for attempt in range(3):
                try:
                    plan = _tidy(script(ch, idea, sources, why)); plan["aspect"] = ch.get("aspect", "16:9")
                    if ch.get("host"):                           # fixed brand look and picture, never the LLM's
                        plan["characters"][ch["host"]["id"]] = ch["host"]["look"]; plan["host"] = ch["host"]; _shape(plan, ch.get("length_s", 10))
                    why = _problem(plan)                         # instant check first, the slow fact check only for a usable script
                    if not why:
                        ok, bad = factcheck(ch, plan, sources)
                        if ok: plan["idea"] = idea; return plan, sources
                        why = f"{bad}"[:600]
                    log("script rejected", why)
                except Exception as e: log("try failed:", repr(e)[:200]); why = None
    return None, "no idea passed the niche guard, research and fact check"

MOVE = 4.05      # seconds of the camera move inside the story: 65 Wan frames (3 s was too rushed for a real move), all of them used so it arrives exactly on the next picture

def _tidy(p):
    """Models sometimes return a list where an object was asked. Raises if the plan cannot be used."""
    c = p.get("characters") or {}
    if isinstance(c, list): c = {str(x.get("id") or x.get("name") or f"p{i}"): " ".join(str(v) for k, v in x.items() if k not in ("id", "name")) for i, x in enumerate(c) if isinstance(x, dict)}
    p["characters"] = {str(k): v if isinstance(v, str) else str(v) for k, v in c.items()}
    for s in p["shots"]:
        s["characters"] = [str(x) for x in (s.get("characters") or [])] if not isinstance(s.get("characters"), str) else [s["characters"]]
        for k in ("still", "move", "line"): s[k] = str(s.get(k) or "")
    p["title"] = str(p["title"])[:100]; p["look"] = str(p.get("look") or "35mm film, natural light"); p["tags"] = [str(x) for x in p.get("tags") or []]
    return p

def _shape(p, length):
    """Owl films: owl, story, owl, story, owl. Code sets the timing, the AI only writes content.
    show = seconds on screen; seconds = seconds filmed. The owl is filmed longer than it is shown: its voice runs on over the story picture."""
    sh = p.get("shots") or []; h = p["host"]["id"]
    if len(sh) != 5: return
    joined = p["connected"] = p.get("connected") is not False
    if joined: story = round(length - 4.2 - MOVE, 2); show = [2.0, MOVE, 0, story, 2.2]          # owl, one unbroken story shot (filmed in two parts), owl
    else: story = round((length - 5.6) / 2, 2); show = [1.9, story, 1.6, story, 2.1]             # owl bridges two separate scenes
    for i, s in enumerate(sh):
        s["name"] = f"s{i + 1}"; s["show"] = show[i]
        if i % 2 == 0: s["kind"] = "speech"; s["characters"] = [h]; s["seconds"] = [3.2, 0, 2.6, 0, 2.3][i]
        else: s["line"] = ""; s["characters"] = [c for c in s.get("characters", []) if c != h]; s["seconds"] = round(story + 0.8, 2); s["kind"] = "action" if s.get("kind") == "action" else "quiet"
    if joined: sh[1]["kind"], sh[3]["kind"] = "action", "quiet"; sh[1]["seconds"] = MOVE; sh[1]["ends_on"] = "s4"
    if sh[1]["kind"] == sh[3]["kind"] == "action": sh[3]["kind"] = "quiet"     # one story shot must bring real sound (Wan films are silent)

def _problem(p):
    """None if the shot list follows the rules, else what is wrong (sent back to the writer)."""
    sh = p.get("shots") or []; h = (p.get("host") or {}).get("id")
    if h:
        if len(sh) != 5: return f'write exactly 5 shots: s1 {h}, s2 story, s3 {h}, s4 story, s5 {h}'
        for i, lo, hi in ((0, 4, 9), (2, 3, 7), (4, 2, 5)):
            n = len((sh[i].get("line") or "").split())
            if not lo <= n <= hi: return f'the line of s{i + 1} has {n} words, it needs {lo} to {hi}'
        chars = p.get("characters") or {}
        if any(c not in chars for s in sh for c in s["characters"]): return "every character id used in a shot must be defined in characters"
        if p.get("connected") and sh[1]["characters"] and not set(sh[1]["characters"]) <= set(sh[3]["characters"]):
            return "s4 must show the same people as s2, because the camera travels from s2 to s4 without a cut"
        if any(not s.get("still") or not s.get("move") for s in sh): return "every shot needs a still and a move description"
        return None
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
