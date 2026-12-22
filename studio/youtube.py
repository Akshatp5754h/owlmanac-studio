"""YouTube upload (Data API v3) and analytics (YouTube Analytics API v2). Free.
Each channel's credentials come from an env var (GitHub secret) named in channels/<name>.json "youtube_secret":
JSON {"client_id", "client_secret", "refresh_token"} made once with tools/yt_auth.py."""
import os, json, datetime
from . import log

SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly",
          "https://www.googleapis.com/auth/yt-analytics.readonly"]

def _creds(ch):
    raw = os.environ.get(ch["youtube_secret"])
    if not raw: return None
    from google.oauth2.credentials import Credentials
    j = json.loads(raw)
    return Credentials(None, refresh_token=j["refresh_token"], client_id=j["client_id"], client_secret=j["client_secret"],
                       token_uri="https://oauth2.googleapis.com/token", scopes=SCOPES)

def upload(ch, video, title, description, tags, thumb):
    """Uploads with the AI disclosure set. Returns the video id or None (no credentials / error)."""
    c = _creds(ch)
    if c is None: log("no YouTube credentials for", ch["name"], "- not uploaded"); return None
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    yt = build("youtube", "v3", credentials=c, cache_discovery=False)
    body = {"snippet": {"title": title[:100], "description": description, "tags": tags[:15], "categoryId": ch.get("category", "1"),
                        "defaultLanguage": ch.get("language", "en")},
            "status": {"privacyStatus": ch.get("visibility", "public"), "selfDeclaredMadeForKids": False,
                       "containsSyntheticMedia": True}}                 # YouTube's altered/synthetic content disclosure
    req = yt.videos().insert(part="snippet,status", body=body, media_body=MediaFileUpload(str(video), chunksize=-1, resumable=True))
    resp = None
    while resp is None: _, resp = req.next_chunk()
    vid = resp["id"]; log("uploaded", vid, resp.get("status", {}).get("privacyStatus"))
    try: yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(thumb))).execute()
    except Exception as e: log("thumbnail not set (needs a verified channel):", repr(e)[:120])
    return vid

def stats(ch, video_ids):
    """Views, average % watched, likes per video over its lifetime (YouTube Analytics). Returns {id: {...}}."""
    c = _creds(ch)
    if c is None or not video_ids: return {}
    from googleapiclient.discovery import build
    ya = build("youtubeAnalytics", "v2", credentials=c, cache_discovery=False); out = {}
    for i in range(0, len(video_ids), 50):
        ids = ",".join(video_ids[i:i + 50])
        try:
            r = ya.reports().query(ids="channel==MINE", startDate="2020-01-01", endDate=datetime.date.today().isoformat(),
                                   metrics="views,averageViewPercentage,likes,subscribersGained", dimensions="video", filters=f"video=={ids}").execute()
            for row in r.get("rows", []): out[row[0]] = dict(zip(["views", "avg_pct", "likes", "subs"], row[1:]))
        except Exception as e: log("analytics failed", repr(e)[:150])
    return out
