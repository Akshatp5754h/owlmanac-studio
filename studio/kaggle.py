"""Kaggle web API (the kaggle CLI hangs on some machines). Token: ~/.kaggle/access_token or env KAGGLE_TOKEN."""
import os, sys, json, time, subprocess, pathlib, urllib.request, urllib.parse
from . import ROOT, log

API = "https://www.kaggle.com/api/v1"
USER = os.environ.get("KAGGLE_USER", "akshatgogari")
TOKFILE = pathlib.Path(os.path.expanduser(os.path.join("~", ".kaggle", "access_token")))

def token():
    t = os.environ.get("KAGGLE_TOKEN")
    if t and not TOKFILE.exists():                       # the actor scripts read the file
        TOKFILE.parent.mkdir(parents=True, exist_ok=True); TOKFILE.write_text(t.strip())
    return (t or TOKFILE.read_text()).strip()

def _get(path, timeout=90):
    q = urllib.request.Request(API + path, headers={"Authorization": "Bearer " + token()})
    return json.loads(urllib.request.urlopen(q, timeout=timeout).read())

def status(slug):
    try: return _get(f"/kernels/status?userName={USER}&kernelSlug={slug}").get("status", "unknown")
    except Exception as e: return f"api-error {e!r}"[:120]

def push(script, scene_json, *extra):
    """Runs one of actors/*.py with --push. Returns True if Kaggle accepted it."""
    token()
    r = subprocess.run([sys.executable, script, str(scene_json), *extra, "--push"], cwd=ROOT / "actors", capture_output=True, text=True,
                       env=dict(os.environ, KAGGLE_USER=USER))
    out = (r.stdout + r.stderr)[-1500:]; ok = '"hasError":false' in out.replace(" ", "")
    log("push", pathlib.Path(script).name, "ok" if ok else "FAILED", "" if ok else out)
    return ok

def wait(slugs, limit_min=180, every=60):
    """Waits until every notebook is complete/error. Never cancels anything."""
    end = time.time() + limit_min * 60; st = {}
    time.sleep(30)
    while time.time() < end:
        st = {s: status(s) for s in slugs}
        if all(v in ("complete", "error", "cancelAcknowledged") for v in st.values()): break
        time.sleep(every)
    log("notebooks", st); return st

def fetch(slug, dest, pattern=(".mp4", ".json", ".png")):
    """Downloads a finished notebook's output files; returns (files, log text)."""
    dest = pathlib.Path(dest); dest.mkdir(parents=True, exist_ok=True)
    j = _get(f"/kernels/output?userName={USER}&kernelSlug={slug}", timeout=180)
    text = j.get("log") or ""
    try: text = "".join(x.get("data", "") for x in json.loads(text))
    except Exception: pass
    (dest / "log.txt").write_text(text, encoding="utf-8")
    got = []
    for f in j.get("files", []):
        name = pathlib.Path(f["fileName"]).name
        if name.endswith(pattern):
            for _ in range(3):
                try: urllib.request.urlretrieve(f["url"], dest / name); got.append(dest / name); break
                except Exception as e: log("download retry", name, repr(e)[:80]); time.sleep(5)
    return got, text
