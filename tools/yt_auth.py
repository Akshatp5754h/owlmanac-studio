"""Run ONCE per YouTube channel on your own PC: python tools/yt_auth.py client_secret.json
Opens Google's sign-in page; choose the channel's account and click Allow. Prints one line of JSON:
save it as a GitHub secret with the name given in channels/<name>.json "youtube_secret"."""
import sys, json
from google_auth_oauthlib.flow import InstalledAppFlow
SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly",
          "https://www.googleapis.com/auth/yt-analytics.readonly"]
flow = InstalledAppFlow.from_client_secrets_file(sys.argv[1], SCOPES)
c = flow.run_local_server(port=0, prompt="consent", access_type="offline")
print(json.dumps({"client_id": c.client_id, "client_secret": c.client_secret, "refresh_token": c.refresh_token}))
