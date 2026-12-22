"""Free research source: Wikipedia (Wikimedia API, CC BY-SA: cite it), and YouTube search
(YouTube Data API, free key, optional) to see what is doing well in the niche."""
import os, json, re, random, pathlib, urllib.request, urllib.parse
from . import log

UA = {"User-Agent": "OwlmanacStudio/1.0 (automatic research for short films)"}

def _get(url, timeout=40):
    """Polite: one request per second, backs off on 429 (Wikimedia rate limit)."""
    import time
    for i in range(5):
        time.sleep(1.0)
        try: return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read())
        except urllib.error.HTTPError as e:
            if e.code != 429 or i == 4: raise
            time.sleep(10 * (i + 1))

BAD_TITLE = re.compile(r"\((\d{4} )?(film|TV series|television series|video game|novel|album|song|web series)\)|^List of|disambiguation", re.I)

# "X is a 2003 American epic period action drama film": made-up stories and pop culture are not history sources
FICTION = re.compile(r"\b(is|was|are) (a|an|the) ([\w'\u2019,.&-]+ ){0,9}?(film|films|album|song|single|EP|band|rapper|singer|musical|novel|sitcom|television|TV|video game|web series|podcast|comic|manga|anime|season|episode|short story|poem|play)\b")
def _words(x): return {w for w in re.findall(r"[^\W_]{3,}", x.lower()) if w not in ("the", "and", "for", "who", "that", "with")}
def _related(a, b): return len(_words(a) & _words(b)) >= 0.6 * max(1, len(_words(a)))

def wiki_search(query, site="en.wikipedia.org", n=4):
    q = urllib.parse.urlencode({"action": "query", "list": "search", "srsearch": query, "srlimit": n, "format": "json"})
    for i in range(2):
        try: return [h["title"] for h in _get(f"https://{site}/w/api.php?{q}")["query"]["search"]]
        except Exception as e: log("wiki search failed", site, repr(e)[:100])
    return []

def wiki_page(title, site="en.wikipedia.org", chars=6500):
    """(real title, text) of an article, following redirects; ("", "") if there is none or it is not about something real."""
    q = urllib.parse.urlencode({"action": "query", "prop": "extracts|pageprops", "ppprop": "disambiguation", "explaintext": 1, "titles": title, "format": "json", "redirects": 1})
    try: page = next(iter(_get(f"https://{site}/w/api.php?{q}")["query"]["pages"].values()))
    except Exception as e: log("wiki text failed", title, repr(e)[:100]); return "", ""
    name, text = page.get("title", ""), re.sub(r"\n{3,}", "\n\n", page.get("extract") or "")[:chars]
    bad = len(text) < 1200 or BAD_TITLE.search(name) or "pageprops" in page or re.search(r"may (also )?refer to|(given|first|family) name|surname", text[:300]) or FICTION.search(text[:500])
    return ("", "") if bad else (name, text)

def gather(topic, queries, max_sources=2):
    """Returns a list of {title, url, text}: the event's own article first, then at most one related one. Without its own article the idea is dropped:
    a loose search once gave a rapper and a TV season as sources for a war (soak test, 2026-12-22)."""
    out = []; names = [str(x) for x in list(queries)[:3]] or [topic]
    def add(name, text): out.append({"title": name, "url": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(name.replace(" ", "_")), "text": text, "site": "en.wikipedia.org"})
    for q in names:
        name, text = wiki_page(q)
        if not name:
            for t in wiki_search(q, n=3):
                if _related(q, t): name, text = wiki_page(t)
                if name: break
        if name: add(name, text); break
    if out:
        for t in wiki_search(out[0]["title"], n=4):
            if len(out) >= max_sources: break
            if t == out[0]["title"]: continue
            name, text = wiki_page(t)
            if name and name != out[0]["title"] and (_related(out[0]["title"], name) or out[0]["title"].lower() in text.lower()): add(name, text)
    log("research", topic, "->", [s["title"] for s in out]); return out

_strange = None
SAVED = pathlib.Path(__file__).with_name("strange_events.json")      # a copy of the list (Wikipedia, CC BY-SA 4.0) for days when the site does not answer
def strange_events(told=(), n=30):
    """Real, odd and little-known events: a random part of Wikipedia's own list of unusual articles (history and military), {article title: note}.
    The AI alone proposes the same five famous events every time or invents some."""
    global _strange
    if _strange is None:
        _strange = {}
        for page in ("History", "Military"):
            q = urllib.parse.urlencode({"action": "parse", "page": f"Wikipedia:Unusual articles/{page}", "prop": "wikitext", "redirects": 1, "format": "json"})
            try: text = _get(f"https://en.wikipedia.org/w/api.php?{q}")["parse"]["wikitext"]["*"]
            except Exception as e: log("list of unusual articles failed", page, repr(e)[:100]); _strange = json.loads(SAVED.read_text(encoding="utf-8")); break
            text = re.split(r"\n===? ?(21st century|Weapons)", text)[0] if page == "History" else text
            for row in re.split(r"\n\|-", text):
                m = re.search(r"'''\[\[([^\]|#]+)(?:\|[^\]]*)?\]\]'''[^\n]*\n\|(.*)", row, flags=re.S)
                if not m: continue
                note = re.sub(r"<ref.*?(/>|</ref>)|\{\{[^}]*\}\}|width=\"\d+%\" *\|", "", m[2], flags=re.S); note = re.sub(r"\[\[(?:[^\]|]*\|)?([^\]]*)\]\]", r"\1", note)
                _strange[m[1].strip()] = " ".join(re.sub(r"'{2,}|\|\}", "", note).split())[:170]
    left = [x for x in _strange if x.lower() not in told]; log("unusual articles:", len(_strange), "in the list,", len(left), "not told yet")
    return {x: _strange[x] for x in random.sample(left, min(n, len(left)))}

def youtube_top(query, n=15):
    """What is getting views for this kind of topic right now (titles and view counts). Needs YOUTUBE_API_KEY (free)."""
    k = os.environ.get("YOUTUBE_API_KEY")
    if not k: return []
    try:
        s = _get("https://www.googleapis.com/youtube/v3/search?" + urllib.parse.urlencode(
            {"part": "snippet", "q": query, "type": "video", "order": "viewCount", "publishedAfter": _days_ago(30), "maxResults": n, "key": k}))
        ids = ",".join(i["id"]["videoId"] for i in s.get("items", []))
        v = _get("https://www.googleapis.com/youtube/v3/videos?" + urllib.parse.urlencode({"part": "statistics,snippet", "id": ids, "key": k}))
        return [{"title": i["snippet"]["title"], "views": int(i["statistics"].get("viewCount", 0))} for i in v.get("items", [])]
    except Exception as e: log("youtube search failed", repr(e)[:120]); return []

def _days_ago(d):
    import datetime
    return (datetime.datetime.utcnow() - datetime.timedelta(days=d)).strftime("%Y-%m-%dT%H:%M:%SZ")
