"""Read-only check of every channel's YouTube token (run by the 'check' workflow). Uploads nothing.
Prints the channel the token belongs to, whether it is long-upload/thumbnail eligible, and whether Analytics answers."""
import sys, json, pathlib, datetime
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from studio.youtube import _creds
from googleapiclient.discovery import build

ok = True
for p in sorted(pathlib.Path(__file__).resolve().parents[1].glob("channels/*.json")):
    ch = json.load(open(p))
    if not ch.get("enabled", True): continue
    c = _creds(ch)
    if c is None: print(f"{ch['name']}: no token in secret {ch['youtube_secret']}"); ok = False; continue
    try:
        yt = build("youtube", "v3", credentials=c, cache_discovery=False)
        r = yt.channels().list(part="snippet,status,statistics", mine=True).execute()["items"][0]
        st = r.get("status", {})
        print(f"{ch['name']}: token OK -> channel '{r['snippet']['title']}' ({r['id']}), "
              f"subscribers {r['statistics'].get('subscriberCount')}, videos {r['statistics'].get('videoCount')}, "
              f"long uploads {st.get('longUploadsStatus')}, made for kids {st.get('madeForKids')}")
        ya = build("youtubeAnalytics", "v2", credentials=c, cache_discovery=False)
        a = ya.reports().query(ids="channel==MINE", startDate="2020-01-01", endDate=datetime.date.today().isoformat(), metrics="views").execute()
        print(f"{ch['name']}: analytics OK, lifetime views {a.get('rows', [[0]])[0][0] if a.get('rows') else 0}")
    except Exception as e:
        print(f"{ch['name']}: FAILED {e!r}"[:400]); ok = False
sys.exit(0 if ok else 1)
