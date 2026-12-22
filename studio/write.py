"""Topic -> niche guard -> research -> script (shot list) -> fact check -> title/description.
All steps use our own free text AI (llm.py). A failed guard or fact check means no video."""
import random, re, time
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

# The model alone proposes the same ten famous events every time, so every list of ideas starts from other random corners of history.
PLACES = ["West Africa", "Ethiopia", "Egypt", "the Ottoman Empire", "Persia", "India", "Tibet and the Himalayas", "China", "Korea", "Japan", "South East Asia", "the Pacific islands", "Australia", "the Arctic",
          "Antarctica", "Canada", "the American frontier", "Mexico", "the Andes", "Brazil", "the Caribbean", "Iceland and Scandinavia", "Russia and Siberia", "the Balkans", "Italy", "Spain and Portugal", "France", "Britain", "Germany", "Central Europe", "the open ocean"]
THEMES = ["a shipwreck or lost ship", "an invention that surprised everyone", "a daring escape", "an animal that changed events", "a strange coincidence", "a lone survivor", "a great hoax", "a lost expedition", "a brave messenger",
          "a siege", "a discovery by accident", "a natural disaster", "a queen or king's bold trick", "a rescue against the odds", "an unsolved mystery", "a lost city or treasure", "a race against time", "a first flight, climb or voyage"]

def ideas(ch, history, n=6, told=()):
    past = "\n".join(f"- {h['title']}{' [' + h['event'] + ']' if h.get('event') else ''} ({h.get('views', '?')} views)" for h in history[-60:]) or "none yet"
    trend = research.youtube_top(ch["niche"][:80])
    trend_txt = "\n".join(f"- {t['title']} ({t['views']} views)" for t in trend[:12]) or "not available"
    pool = research.strange_events(told) if ch.get("research") == "facts" else {}; term = TXT
    if len(pool) >= 2 * n:
        real = "Choose ONLY from these real events and stories (Wikipedia articles). The search term is the exact article title. Take the ones that make the strongest single picture and need the least explanation:\n" + "\n".join(f"- {k}: {v}" for k, v in pool.items()) + "\n"
        term = {"type": "string", "enum": list(pool)}              # it cannot invent an event
    else:
        real = ("Every idea must be ONE real, well-documented event or legend that has its own English Wikipedia article. Prefer surprising, little-known ones over famous ones. "
            "The first search term is the exact title of that article. All ideas must be different events.\n"
            "Look in these corners of history first (skip one if you know no real event there): " + "; ".join(f"{t} in {p}" for t, p in zip(random.sample(THEMES, n), random.sample(PLACES, n))) + ".\n" if ch.get("research") == "facts" else "")
    r = ask_json("You are the showrunner of a YouTube channel that makes photoreal AI short films. You pick ideas that can go viral.",
        f"""Channel niche: {ch['niche']}
Must: {ch.get('must')}
Never: {ch.get('never')}
Our past videos and their views (learn what works, never repeat a story):
{past}
What gets views in this niche on YouTube this month:
{trend_txt}
{real}Propose {n} new film ideas of {ch.get('length_s', 10)} seconds each. Each: a gripping single moment, one emotion, visually spectacular, filmable in ONE place with 1-2 characters.
JSON: {{"ideas": [{{"title": "...", "logline": "...", "why_viral": "...", "search_terms": ["..."]}}]}}""", temp=0.9, schema=_obj(ideas=_arr(_obj(title=TXT, logline=TXT, why_viral={"type": "string", "maxLength": 120}, search_terms=_arr(term, 1, 1 if term is not TXT else 3)), n, n)))
    return r.get("ideas", [])

def guard(ch, idea_list):
    """Niche guard: strict yes/no for every idea, in one question. Off-niche ideas never get made."""
    r = ask_json("You check that video ideas fit a YouTube channel's niche. Be strict.",
        f"""Niche: {ch['niche']}\nNever allowed: {ch.get('never')}\nEvery idea is about a real event with its own encyclopedia article: judge only whether it fits, not whether it happened or how well known it is.
Ideas:
""" + "\n".join(f"{i + 1}. {x['title']}: {x['logline']}" for i, x in enumerate(idea_list)) + """
JSON: {"verdicts": [{"idea": 1, "fits": true or false, "reason": "a few words"}]}""", temp=0.0, max_tokens=900,
        schema=_obj(verdicts=_arr(_obj(idea={"type": "integer"}, fits=YES, reason={"type": "string", "maxLength": 120}), len(idea_list), len(idea_list))))
    ok = {v.get("idea"): v for v in r.get("verdicts", []) if isinstance(v, dict)}
    for i, x in enumerate(idea_list): log("guard", x["title"], bool(ok.get(i + 1, {}).get("fits")), str(ok.get(i + 1, {}).get("reason", "no verdict"))[:100])
    return [x for i, x in enumerate(idea_list) if ok.get(i + 1, {}).get("fits") is True]

DESK = "You are the writing desk of a channel that makes short photoreal films. You write shot lists and you check facts strictly."

def _sources(sources):
    """Always first and always identical, so the AI reads it once for all tries and checks of one idea."""
    return "SOURCES:\n" + ("\n\n".join(f"[S{i + 1}] {s['title']} ({s['url']})\n{s['text'][:6500 if i == 0 else 1500]}" for i, s in enumerate(sources)) or "none") + "\n\n"

def script(ch, idea, sources, problem=None):
    facts = ch.get("research") == "facts"
    rule = ("Only show events, names and details that the SOURCES support. Where sources disagree, follow the oldest primary text. "
            "Cite the source ids you used." if facts else "This is an original story: no real people, no factual claims.")
    h = ch.get("host")
    if h:   # the channel's mascot: the same brand owl opens every film and speaks the hook
        rule += (f"\nThe channel host is character \"{h['id']}\": {h['look']}. It is the storyteller: it opens and closes the film, and its voice tells the story over the pictures. Write exactly 5 shots in this order:\n"
                 f"s1 owl: kind \"speech\", characters [\"{h['id']}\"], close-up ({h.get('role', 'it looks into the camera')}). It sits in the SAME PLACE, light and weather as the story. Line of 5 to 8 words: the hook, people must need to know what happens next. Never a greeting.\n"
                 f"s2 story: starts on a CLOSE DETAIL of the scene (a hand, an object, a face). No line. characters: the people of the story, never \"{h['id']}\". "
                 f"Its \"still\" is that close detail. Its \"move\" is ONE continuous camera move with no cut that travels from this detail to the picture of s4 (pulls back, rises, or follows the hand or the look) and says what comes into view. Only the camera travels: the people stay where they are and move a little, because the move must end exactly on the picture of s4.\n"
                 f"s3 owl: kind \"speech\". Line of 4 to 6 words: the turn of the story. Normally only its VOICE is heard here, over s2 and s4.\n"
                 f"s4 story: what that camera move reveals: the SAME place at the same moment seen wider, with the detail of s2 still visible in it, same people, clothes and light. Its \"still\" names these people again and says where they stand. Then its most striking moment happens. No line.\n"
                 f"s5 owl again, same place as s1, kind \"speech\". Line of 3 or 4 words, never more: the ending that stays with you.\n"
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

LINES = {"s1": (4, 9), "s3": (3, 7), "s5": (2, 5)}               # words each owl line may have (its time on screen)

def _statements(plan):
    """Everything the film claims, one by one, so nothing is skipped: {key: [statements]}."""
    sh = {s["name"]: s for s in plan.get("shots", [])}; h = (plan.get("host") or {}).get("id")
    out = {"title": [plan.get("title", "")], "description": [x for x in re.split(r"(?<=[.!?])\s+", plan.get("description") or "") if x.strip()][:4]}
    for k, s in sh.items():
        if s.get("line"): out[k] = [s["line"]]
        elif h not in s.get("characters", []): out[k] = [f"Picture: {s.get('still')} {s.get('move')}"[:500]]
    return {k: v for k, v in out.items() if any(v)}

def check(statements, sources, film=""):
    """The fact check itself. Returns [(verdict, evidence)] for the statements, in order. The evidence is asked first: a verdict without it was guesswork."""
    n = len(statements); item = _obj(nr={"type": "integer"}, evidence={"type": "string", "maxLength": 200}, verdict={"type": "string", "enum": ["supported", "harmless", "contradicted", "invented"]})
    r = ask_json(DESK, _sources(sources) + f"""TASK: check the statements of a short film against the sources above. The film: {film}
STATEMENTS:
""" + "\n".join(f"{i + 1}. {x}" for i, x in enumerate(statements)) + """
For each statement first give the evidence: the few words of the sources about it (or "nothing"). Then the verdict:
"supported": the sources say this, in any words, also when it is shortened, rounded or simplified.
"harmless": it claims no fact: a feeling, a question, a general remark, an image of speech that leaves a true impression. For a "Picture": staging the sources do not mention (faces, clothes, weather, light, camera, gestures, an ordinary unnamed person).
"contradicted": the sources say something different: another number, date, place, person, cause or outcome, a certainty where the sources say it is unknown or disputed, or an image of speech that leaves a false impression (calling a thing poison that harmed nobody by poison, a happy end for someone who died in prison).
"invented": a definite historical fact that is not in the sources.
JSON: {"checks": [{"nr": 1, "evidence": "...", "verdict": "..."}]}""", temp=0.0, max_tokens=150 + 110 * n, schema=_obj(checks=_arr(item, n, n)))
    return [(c["verdict"], c["evidence"]) for c in r["checks"]]

def factcheck(ch, plan, sources, only=None):
    """{} if everything is right, else {part of the film: what is wrong with it}. `only`: the parts that changed since the last check."""
    if ch.get("research") != "facts": return {}
    st = [(k, x) for k, v in _statements(plan).items() if only is None or k in only for x in v]; bad = {}
    if not st: return {}
    for (k, x), (verdict, ev) in zip(st, check([x for _, x in st], sources, f"{plan.get('title')}. {plan.get('description')}")):
        if verdict in ("contradicted", "invented"): bad[k] = (bad.get(k, "") + f' "{x[:160]}" is {verdict}; the sources say: {ev}').strip()
    log("factcheck", "passed" if not bad else bad); return bad

def _short(plan):
    """The owl lines that do not fit their time on screen."""
    out = {}
    for s in plan.get("shots", []):
        if s["name"] in LINES and plan.get("host"):
            n = len(s["line"].split()); lo, hi = LINES[s["name"]]
            if not lo <= n <= hi: out[s["name"]] = f"\"{s['line']}\" has {n} words, it needs {lo} to {hi}"
    return out

def _rewrite(plan, sources, bad):
    """Repairs only the faulty parts (seconds, not the 3 minutes of a new script)."""
    sh = {s["name"]: s for s in plan["shots"]}; ask = []; props = {}
    for k, why in bad.items():
        if k in LINES: ask.append(f"- {k}: 5 different new versions of this spoken line, each {LINES[k][0]} to {LINES[k][1] - 1} words. Fault: {why}"); props[k] = _arr({"type": "string", "maxLength": 70}, 5, 5)
        elif k in sh: ask.append(f"- {k}: the picture, with new \"still\" and \"move\", changing only what is wrong. Fault: {why}"); props[k] = _obj(still=TXT, move=TXT)
        else: ask.append(f"- {k}: a new {k}{' of at most 60 characters' if k == 'title' else ' of 2 short sentences'}. Fault: {why}"); props[k] = TXT
    r = ask_json(DESK, _sources(sources) + f"""TASK: repair the faulty parts of this short film. Keep everything true to the sources above.
Title: {plan['title']}
Description: {plan.get('description')}
Spoken by the storyteller: s1 (hook) "{sh['s1']['line']}", s3 (turn) "{sh.get('s3', {}).get('line', '')}", s5 (ending) "{sh.get('s5', {}).get('line', '')}"
""" + "".join(f"Picture {k}: still: {sh[k]['still']} move: {sh[k]['move']}\n" for k in bad if k in sh and k not in LINES) + "Repair:\n" + "\n".join(ask) + """
Every spoken line is a complete, clear sentence that fits the other lines. Answer in JSON with exactly these keys: """ + ", ".join(props), temp=0.7, max_tokens=250 + 250 * len(bad), schema=_obj(**props))
    for k in bad:
        if k in LINES:
            good = [x for x in map(_clean, r[k]) if LINES[k][0] <= len(x.split()) <= LINES[k][1]]
            if good: sh[k]["line"] = good[0]
        elif k in sh: sh[k]["still"], sh[k]["move"] = _clean(r[k]["still"]), _clean(r[k]["move"])
        else: plan[k] = r[k][:100] if k == "title" else r[k]
    log("repaired", {k: (sh[k]["line"] if k in LINES else "picture" if k in sh else plan[k]) for k in bad})

def finished(ch, plan, sources, rounds=5, todo=None):
    """Checks and repairs a script until everything fits. None if it is good, else what is still wrong."""
    bad = {}
    for i in range(rounds):
        bad = _short(plan) if ch.get("host") else {}
        if not bad:
            why = _problem(plan)
            if why: return why                                   # a fault in the structure needs a new script
            bad = factcheck(ch, plan, sources, todo)
            if not bad: return None
            todo = set(bad)
        if i < rounds - 1:
            _rewrite(plan, sources, bad)
            if ch.get("host"): _shape(plan, ch.get("length_s", 10))
    return "; ".join(f"{k}: {v}" for k, v in bad.items())[:600]

def about(idea, sources):
    """Is the article really about the idea? Once a spy story got the article of a fantasy author with the same first name, and every line was "true"."""
    r = ask_json(DESK, _sources(sources) + f"""TASK: a colleague wants to make a film from the first source [S1]. The idea: {idea['title']}: {idea['logline']}
Is [S1] about that same event, person, place or legend? Small mistakes in the idea do not matter, another subject with a similar name does.
JSON: {{"subject": "what [S1] is about, a few words", "same": true or false}}""", temp=0.0, max_tokens=120, schema=_obj(subject={"type": "string", "maxLength": 120}, same=YES))
    log("article", r.get("same"), r.get("subject")); return r.get("same") is True

def polish(ch, plan, sources):
    """The three spoken lines decide whether people keep watching: write six sets, let the editor pick the best, keep it only if it is true."""
    sh = {s["name"]: s for s in plan["shots"]}; old = {k: sh[k]["line"] for k in LINES}
    r = ask_json(DESK, _sources(sources) + f"""TASK: write 6 different sets of the three lines the storyteller speaks in this 10 second film. True to the sources above.
Film: {plan['title']}. {plan.get('description')}
Pictures: {sh['s2']['still']} {sh['s2']['move']} Then: {sh['s4']['still']} {sh['s4']['move']}
Lines now: "{old['s1']}" / "{old['s3']}" / "{old['s5']}"
s1, 5 to 8 words: a concrete, surprising fact that makes people need to know more. s3, 4 to 6 words: the turn, something new. s5, 3 or 4 words: an ending that gives a chill.
Say it the way you would tell a friend: simple words, whole sentences with a subject, a verb and "a" or "the" where they belong (never telegram style like "Sewers carried effluent away"), one story from s1 to s5, never the same fact or word twice, no dates, no lecture, no "history remembers". Plain facts people can picture: say who and what, no riddles, no metaphors, no big empty words (silence, power, peace, destiny).
The tone (from another story): "This ship sailed on without her crew." / "Only the lifeboat was gone." / "Nobody was ever found."
JSON: {{"sets": [{{"s1": "...", "s3": "...", "s5": "..."}}]}}""", temp=0.9, max_tokens=900, schema=_obj(sets=_arr(_obj(**{k: {"type": "string", "maxLength": 70} for k in LINES}), 6, 6)))
    sets = [old] + [x for x in ({k: _clean(v) for k, v in s.items()} for s in r["sets"]) if all(LINES[k][0] <= len(x[k].split()) <= LINES[k][1] for k in LINES)]
    random.shuffle(sets)                                         # the editor must not simply like the first one
    n = len(sets); heard = ask_json("You know nothing about history. You hear three lines of a very short film and say what you understood. You are honest when it makes no sense to you.",
        "\n".join(f"{i + 1}. {x['s1']} / {x['s3']} / {x['s5']}" for i, x in enumerate(sets)) + """
For each version: "understood": what happened, to whom, in a few words, or "unclear". "whole": are all three lines complete English sentences, each with a verb and no missing "a" or "the"?
JSON: {"versions": [{"nr": 1, "understood": "...", "whole": true}]}""", temp=0.0, max_tokens=100 + 70 * n, schema=_obj(versions=_arr(_obj(nr={"type": "integer"}, understood={"type": "string", "maxLength": 130}, whole=YES), n, n)))["versions"]
    sets = [dict(x, heard=v["understood"]) for x, v in zip(sets, heard) if v["whole"]] or [dict(x, heard=v["understood"]) for x, v in zip(sets, heard)]
    for _ in range(2):
        if len(sets) < 2: break
        r = ask_json("You are the editor of a very successful channel of 10 second history films. You judge like a viewer who is about to swipe away.",
            f"Film: {plan['title']}\nThe true story: {plan.get('description')}\nThe storyteller's three lines, {len(sets)} versions, each with what a stranger understood:\n" + "\n".join(f"{i + 1}. {x['s1']} / {x['s3']} / {x['s5']} (understood: {x['heard']})" for i, x in enumerate(sets)) +
            "\nA version the stranger misunderstood or found unclear cannot win. Which of the others hooks most, sounds like natural correct English when said aloud (no missing words), tells one story without repeating itself, and ends strongest?\nJSON: {\"why\": \"a few words\", \"best\": 1}",
            temp=0.0, max_tokens=150, schema=_obj(why={"type": "string", "maxLength": 160}, best={"type": "integer", "minimum": 1, "maximum": len(sets)}))
        pick = sets[min(max(int(r["best"]), 1), len(sets)) - 1]; best = {k: pick[k] for k in LINES}
        for k in LINES: sh[k]["line"] = best[k]
        log("lines", " / ".join(best.values()), "| editor:", r.get("why"))
        if best == old or not factcheck(ch, plan, sources, {k for k in LINES if best[k] != old[k]}): return
        sets.remove(pick)
    for k in LINES: sh[k]["line"] = old[k]                       # those were checked already

def review(plan):
    """The last look at the whole film. Returns (score 0-10, {part: fault}, good enough). Every part is judged on its own, evidence first, like the fact check:
    asked for "the biggest fault" of the whole film it threw away good ones (bench run 7), asked whether anything clashes it saw nothing (run 8)."""
    sh = plan["shots"]; h = (plan.get("host") or {}).get("id"); mark = {"type": "integer", "minimum": 1, "maximum": 10}; bad = {}
    part = lambda s: (f'the owl says: "{s["line"]}"' if h in s["characters"] else f'spoken: "{s["line"]}"') if s.get("line") else f"picture: {s['still']} {s['move']}"
    item = _obj(part={"type": "string", "enum": [s["name"] for s in sh]}, shows={"type": "string", "maxLength": 130}, story={"type": "string", "maxLength": 130}, verdict={"type": "string", "enum": ["fits", "opposite"]})
    r = ask_json("You compare the parts of a short film with its story. You use only the text in front of you, never what you remember about history: that was checked by someone else.",
        f"""THE STORY: {plan['title']}. {plan.get('description')}
THE FILM (the owl is the storyteller and is not part of the story):
""" + "\n".join(f"{s['name']}: {part(s)}" for s in sh) + """
For every part: "shows": who or what is in it and what happens, a few words. "story": what the story above says about exactly that (who is it, which animal or person, how old, how many, alive or dead, what happened), or "nothing". Then the verdict:
"fits": it can be true together with the story and the other parts. Showing less, another moment, or details the story leaves out also fits.
"opposite": it cannot be true together with the story or another part: another kind of person or animal in the main role, people where there are none, alive where someone died, the wrong winner.
JSON: {"parts": [{"part": "s1", "shows": "...", "story": "...", "verdict": "fits"}]}""", temp=0.0, max_tokens=130 * len(sh) + 100, schema=_obj(parts=_arr(item, len(sh), len(sh))))
    for x in r["parts"]:
        if x["verdict"] == "opposite": bad[x["part"]] = f"it shows: {x['shows']}; but the story is: {x['story']}"
    talk = [s for s in sh if s.get("line")]
    if talk:                                                     # a line is broken when a careful speaker would have to change it
        r = ask_json("You correct English. You change as little as possible.", "\n".join(f"{s['name']}: {s['line']}" for s in talk) + """
Write each line again as one complete, correct English sentence with a subject and a verb. If it already is one, repeat it exactly, word for word; do not improve the style. Add a missing "a", "the" or verb, correct a wrong verb form, and turn a fragment such as "The king who never ruled." into a sentence.
JSON: {"lines": [{"part": "s1", "correct": "..."}]}""", temp=0.0, max_tokens=60 * len(talk) + 60, schema=_obj(lines=_arr(_obj(part={"type": "string", "enum": [s["name"] for s in talk]}, correct={"type": "string", "maxLength": 100}), len(talk), len(talk))))
        plain = lambda x: re.sub(r"[^a-z0-9' ]", "", x.lower().replace("\u2019", "'").replace("-", " ")).split(); new = {x["part"]: _clean(x["correct"]) for x in r["lines"]}
        for s in talk:
            if s["name"] in new and plain(new[s["name"]]) != plain(s["line"]): bad[s["name"]] = (bad.get(s["name"], "") + f" it is not a complete, correct sentence; correct would be \"{new[s['name']]}\"").strip()
    r = ask_json("You are the editor of a very successful channel of 10 second history films. You are honest and hard to please.", f"The film, as a stranger hears it: " + " / ".join(s["line"] for s in talk) + f"""
The true story: {plan.get('description')}
Marks from 1 to 10, where 5 is average and 8 is rare: "hook" (does the first line stop people from swiping?), "clear" (does a stranger understand what happened, to whom?), "ending" (does the last line stay with you?).
JSON: {{"hook": 5, "clear": 5, "ending": 5}}""", temp=0.0, max_tokens=60, schema=_obj(hook=mark, clear=mark, ending=mark))
    score = round((r["hook"] * 2 + r["clear"] + r["ending"]) / 4, 1); log("review", score, bad or "ok", r)
    return score, bad, min(r["hook"], r["clear"]) >= 5

def favourite(good):
    """Marks are nearly always the same, so the finished stories are compared side by side."""
    if len(good) < 2: return good[0]
    good = random.sample(good, len(good))
    r = ask_json("You run a very successful channel of 10 second history films. You choose which film is made today.", "\n".join(f"{i + 1}. {p['title']}. {p.get('description')} The storyteller says: " + " / ".join(s["line"] for s in p["shots"] if s.get("line")) for i, (_, p, _) in enumerate(good)) + """
Which one would most people watch to the end and send to a friend? It must be surprising, clear at once without knowing anything about it, and a sight worth seeing. Not cruel, not about a people or religion being made fun of.
JSON: {"why": "a few words", "best": 1}""", temp=0.0, max_tokens=150, schema=_obj(why={"type": "string", "maxLength": 160}, best={"type": "integer", "minimum": 1, "maximum": len(good)}))
    x = good[min(max(int(r["best"]), 1), len(good)) - 1]; log("favourite", x[1]["title"], "|", r.get("why")); return x

def plan_video(ch, history, rounds=4, want=3, minutes=40):
    """Returns (plan, sources) or (None, reason): the best of `want` finished stories, or the best so far when the time is up.
    No single bad answer of the AI may end the run: it costs one try, then one idea."""
    told = {str(x).lower() for h in history for x in (h["title"], h.get("event")) if x}; event = lambda x: str((x.get("search_terms") or [x.get("title")])[0])
    good = []; spare = []; t0 = time.time(); late = lambda: time.time() - t0 > 60 * minutes * (1 if good else 1.5 if spare else 99)
    for _ in range(rounds):                                      # a new list of ideas while there are not enough good stories
        if len(good) >= want or late(): break
        try:
            new = []
            for x in ideas(ch, history, told=told):
                if x.get("title") and x.get("logline") and not {x["title"].lower(), event(x).lower()} & (told | {event(y).lower() for y in new}): new.append(x)
            todo = guard(ch, new) if new else []
        except Exception as e: log("no usable ideas:", repr(e)[:150]); continue
        for idea in todo:
            if len(good) >= want or late(): break
            facts = ch.get("research") == "facts"
            try:
                sources = research.gather(idea["title"], idea.get("search_terms", [])) if facts else []
                if facts and not sources: log("no article of its own, next idea"); continue
                idea["event"] = sources[0]["title"] if sources else event(idea)        # the article's name: one event is told once, whatever the title
                if idea["event"].lower() in told: log("already told, next idea"); continue
                told |= {idea["event"].lower(), event(idea).lower()}
                if facts and not about(idea, sources): continue
            except Exception as e: log("idea failed:", repr(e)[:200]); continue
            why = None
            for attempt in range(2):
                try:
                    plan = _tidy(script(ch, idea, sources, why)); plan["aspect"] = ch.get("aspect", "16:9")
                    if ch.get("host"):                           # fixed brand look and picture, never the LLM's
                        plan["characters"][ch["host"]["id"]] = ch["host"]["look"]; plan["host"] = ch["host"]; _shape(plan, ch.get("length_s", 10))
                    why = finished(ch, plan, sources)
                    if not why:
                        if ch.get("host"): polish(ch, plan, sources)
                        score, bad, strong = review(plan)
                        for _ in range(2):                       # repair the faulty part (under a minute), not a new script (five)
                            if not bad or why: break
                            _rewrite(plan, sources, bad)
                            if ch.get("host"): _shape(plan, ch.get("length_s", 10))
                            why = finished(ch, plan, sources, 3, set(bad))
                            if not why: score, bad, strong = review(plan)
                        if bad and not why: why = "; ".join(f"{k}: {v}" for k, v in bad.items())
                    if not why:
                        plan["idea"] = idea; plan["score"] = score; (good if strong else spare).append((score, plan, sources)); log("story" if strong else "second choice", score, plan["title"]); break
                    log("script rejected", why)
                except Exception as e: log("try failed:", repr(e)[:200]); why = None
    good = good or spare                                         # true and in good English, only not exciting enough for the first choice
    if not good: return None, "no idea passed the niche guard, research, fact check and review"
    try: score, plan, sources = favourite(good)
    except Exception as e: log("favourite failed:", repr(e)[:150]); score, plan, sources = max(good, key=lambda x: x[0])
    log("best of", len(good), "stories:", score, plan["title"]); return plan, sources

MOVE = 4.05      # seconds of the camera move inside the story: 65 Wan frames (3 s was too rushed for a real move), all of them used so it arrives exactly on the next picture

def _clean(x):
    """Quote marks around a line and notes to the crew are not part of the film."""
    x = re.sub(r"\b(line|voice|voiceover|narration)\s*:\s*(\"[^\"]*\"?)?\s*$", "", str(x or ""), flags=re.I)      # old spoken words left in a shot's directions
    x = re.sub(r"\b(No (spoken |audio )?(line|dialogue|speech|voice)|Connected: ?(true|false))\b[.,]?", "", x, flags=re.I)
    return re.sub(r"\s{2,}", " ", x).strip().strip('"\u201c\u201d').strip()

def _tidy(p):
    """Models sometimes return a list where an object was asked. Raises if the plan cannot be used."""
    c = p.get("characters") or {}
    if isinstance(c, list): c = {str(x.get("id") or x.get("name") or f"p{i}"): " ".join(str(v) for k, v in x.items() if k not in ("id", "name")) for i, x in enumerate(c) if isinstance(x, dict)}
    p["characters"] = {str(k): v if isinstance(v, str) else str(v) for k, v in c.items()}
    for s in p["shots"]:
        s["characters"] = [str(x) for x in (s.get("characters") or [])] if not isinstance(s.get("characters"), str) else [s["characters"]]
        for k in ("still", "move", "line"): s[k] = _clean(s.get(k))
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
    if joined: sh[1]["kind"], sh[3]["kind"] = "action", "quiet"; sh[1]["seconds"] = MOVE; sh[1]["ends_on"] = "s4"; sh[3]["characters"] = list(dict.fromkeys(sh[1]["characters"] + sh[3]["characters"]))[:3]     # the camera never leaves them
    if joined:
        for c in sh[1]["characters"]:                            # the picture where the camera arrives must really show them
            if c in p["characters"] and not any(w in sh[3]["still"].lower() for w in re.findall(r"[a-z]{3,}", c.lower())): sh[3]["still"] += f" In the middle of the picture, seen full length: {p['characters'][c]}"
    if sh[1]["kind"] == sh[3]["kind"] == "action": sh[3]["kind"] = "quiet"     # one story shot must bring real sound (Wan films are silent)

def _problem(p):
    """None if the shot list follows the rules, else what is wrong (sent back to the writer)."""
    sh = p.get("shots") or []; h = (p.get("host") or {}).get("id")
    if h:
        if len(sh) != 5: return f'write exactly 5 shots: s1 {h}, s2 story, s3 {h}, s4 story, s5 {h}'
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
