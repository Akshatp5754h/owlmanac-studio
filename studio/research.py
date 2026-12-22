"""Free research sources: Wikipedia and Wikisource (Wikimedia API, CC BY-SA: cite them), and YouTube search
(YouTube Data API, free key, optional) to see what is doing well in the niche."""
import os, json, re, urllib.request, urllib.parse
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

def wiki_search(query, site="en.wikipedia.org", n=4):
    q = urllib.parse.urlencode({"action": "query", "list": "search", "srsearch": query, "srlimit": n, "format": "json"})
    try: return [h["title"] for h in _get(f"https://{site}/w/api.php?{q}")["query"]["search"]]
    except Exception as e: log("wiki search failed", site, repr(e)[:100]); return []

def wiki_text(title, site="en.wikipedia.org", chars=6000):
    q = urllib.parse.urlencode({"action": "query", "prop": "extracts", "explaintext": 1, "titles": title, "format": "json", "redirects": 1})
    try:
        pages = _get(f"https://{site}/w/api.php?{q}")["query"]["pages"]
        text = next(iter(pages.values())).get("extract", "")
    except Exception as e: log("wiki text failed", title, repr(e)[:100]); text = ""
    return re.sub(r"\n{3,}", "\n\n", text)[:chars]

def gather(topic, queries, max_sources=3):
    """Returns a list of {title, url, text}: the event's own article first, then related ones. Few and relevant: the AI reads slowly."""
    out, seen = [], set()
    for q in [str(x) for x in list(queries)[:3]] or [topic]:     # a catchy film title finds the wrong articles
        for site in ("en.wikipedia.org", "en.wikisource.org"):
            for t in wiki_search(q, site, n=2 if site == "en.wikipedia.org" else 1):
                if (site, t) in seen or len(out) >= max_sources or BAD_TITLE.search(t): continue   # no films/series/lists as sources
                seen.add((site, t)); text = wiki_text(t, site)
                if len(text) > 400:
                    out.append({"title": t, "url": f"https://{site}/wiki/" + urllib.parse.quote(t.replace(" ", "_")), "text": text, "site": site})
    log("research", topic, "->", [s["title"] for s in out]); return out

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
