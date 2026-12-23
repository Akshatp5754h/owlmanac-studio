"""Automatic choices on CPU: best still per shot (face matches the cast portrait, sharp), best take per shot
(face stays the same person, spoken line is heard), and the quality gate (no passing take -> no video)."""
import itertools, sys, re, difflib, pathlib, subprocess
import numpy as np, cv2
from . import ROOT, log
sys.path.insert(0, str(ROOT / "actors"))
import facecheck as fc                                     # YuNet + SFace, Apache 2.0

def _face_feat(img):
    fc.DET.setInputSize((img.shape[1], img.shape[0])); _, F = fc.DET.detect(img)
    if F is None or not len(F): return []
    return [fc.REC.feature(fc.REC.alignCrop(img, f)) for f in F if f[2] >= 40]

def people(img):
    """How many people are clearly in the picture (torchvision detector, BSD, CPU). Small ones far behind the main person are not counted."""
    global _pd
    import torch
    from torchvision.models.detection import fasterrcnn_mobilenet_v3_large_fpn as net, FasterRCNN_MobileNet_V3_Large_FPN_Weights as W
    if "_pd" not in globals(): _pd = net(weights=W.DEFAULT).eval()
    x = torch.from_numpy(cv2.cvtColor(img, cv2.COLOR_BGR2RGB).copy()).permute(2, 0, 1).float() / 255
    with torch.no_grad(): r = _pd([x])[0]
    h = [float(b[3] - b[1]) for b, l, s in zip(r["boxes"], r["labels"], r["scores"]) if int(l) == 1 and s > 0.7]
    return sum(x > 0.5 * max(h) for x in h) if h else 0

def _still_scores(folder, shot, chars, want=None):
    folder = pathlib.Path(folder); cands = sorted(folder.glob(f"still_{shot}_*.png"))
    if not cands: raise RuntimeError(f"no stills for {shot}")
    refs = [f for c in chars for f in _face_feat(cv2.imread(str(folder / f"ref_{c}.png")))[:1]]; out = {}
    for p in cands:
        img = cv2.imread(str(p)); s = 0.2 * min(cv2.Laplacian(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var() / 400, 1)
        if refs:
            faces = _face_feat(img)
            if not faces: s -= 0.5                           # a character shot whose face is missing or tiny
            else: s += np.mean([max(fc.REC.match(r, f, cv2.FaceRecognizerSF_FR_COSINE) for f in faces) for r in refs])
        n = len(chars) if want is None else want
        if chars and n in (1, 2):                                # run #8: one soldier in the script, two in the chosen picture
            try:
                if people(img) != n and (n == 2 or people(img) > 1): s -= 0.4
            except Exception as e: log("people count skipped", repr(e)[:120])
        out[p.name] = float(s)
    return out

def best_still(folder, shot, chars, want=None):
    sc = _still_scores(folder, shot, chars, want); b = max(sc, key=sc.get); log("still", shot, b, round(sc[b], 2)); return b

def best_pair(folder, a, b, chars_a, chars_b, want_a=None, want_b=None):
    """Linked scenes: picture k of b was drawn from picture k of a, so they must be chosen together."""
    A, B = _still_scores(folder, a, chars_a, want_a), _still_scores(folder, b, chars_b, want_b); k = lambda n: n.rsplit("_", 1)[1]
    best = max(((x, y) for x in A for y in B if k(x) == k(y)), key=lambda q: A[q[0]] + B[q[1]]); log("stills (linked)", best); return {a: best[0], b: best[1]}

def hidden(video):
    """How much of the picture's fine detail is still seen when the smoke (or snow, steam, darkness) covers it best, and at which frame.
    Judged by eye on run #9: clean takes 0.13, melting or ghostly people 0.30 and 0.50."""
    c = cv2.VideoCapture(str(video)); e = []
    while True:
        ok, x = c.read()
        if not ok: break
        x = cv2.cvtColor(cv2.resize(x, (232, 416), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY).astype(np.float32); e.append((x - cv2.GaussianBlur(x, (0, 0), 3)).std())
    if len(e) < 20: return 1.0, 0
    k = int(np.argmin(e[4:-8])) + 4; return float(e[k] / (min(e[0], e[-1]) or 1)), k

def start_crop(picture, z=0.76):
    """Where the calm story shot starts inside its end picture: (left, top, size) as shares. Keeps the faces in view, in the upper third; without faces the middle."""
    im = cv2.imread(str(picture)); h, w = im.shape[:2]; fc.DET.setInputSize((w, h)); _, F = fc.DET.detect(im); x, y = 0.5 - z / 2, 0.45 - z / 2
    F = [f for f in (F if F is not None else []) if f[14] > 0.7]
    if len(F):
        big = max(f[3] for f in F); F = [f for f in F if f[3] > 0.5 * big]
        x = (min(f[0] for f in F) + max(f[0] + f[2] for f in F)) / 2 / w - z / 2; y = min(f[1] + f[3] / 2 for f in F) / h - 0.25 * z
    return [round(float(min(max(v, 0), 1 - z)), 3) for v in (x, y)] + [z]

def audio16k(video):
    """Mono 16 kHz float audio via ffmpeg (avoids PyAV version clashes inside faster-whisper)."""
    import imageio_ffmpeg
    r = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-i", str(video), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"], capture_output=True)
    return np.frombuffer(r.stdout, np.int16).astype(np.float32) / 32768

def whisper():
    global _wm
    if "_wm" not in globals():
        from faster_whisper import WhisperModel
        _wm = WhisperModel("base.en", device="cpu", compute_type="int8")
    return _wm

def heard(video, upto=None):
    """Transcribes a take's sound (faster-whisper on CPU)."""
    a = audio16k(video)[:int(upto * 16000) if upto else None]
    if len(a) < 1600: return ""
    segs, _ = whisper().transcribe(a, vad_filter=False)
    return " ".join(s.text for s in segs if s.no_speech_prob < 0.6).strip()

def spoken(video):
    """(first, last) moment of speech in a take, in seconds."""
    segs, _ = whisper().transcribe(audio16k(video), word_timestamps=True, vad_filter=False); w = [x for s in segs for x in s.words or []]
    return (float(w[0].start), float(w[-1].end)) if w else (0.0, 2.0)

def _words(t): return re.sub(r"[^a-z' ]", " ", t.lower()).split()

def look_steady(video):
    """For the owl: the human face check cannot judge it (it rejected a clean head turn). Compares each frame's colours with the
    first frame: a broken take that changes subject or scene drops. It does NOT prove the bird is identical."""
    H = []
    for im in fc.frames(str(video), 4):
        h = cv2.calcHist([cv2.cvtColor(im, cv2.COLOR_BGR2HSV)], [0, 1], (im.max(axis=2) > 0).astype(np.uint8), [24, 16], [0, 180, 0, 256]); H.append(cv2.normalize(h, h).flatten())
    return float(min(cv2.compareHist(H[0], h, cv2.HISTCMP_CORREL) for h in H[1:])) if len(H) > 1 else 0.0

def arrives(video, target):
    """How well the last frame of a camera move matches the picture the next shot starts from (1 = same). A miss would show as a jump."""
    F = fc.frames(str(video), 8); im = F[-1]; ys, xs = np.where(im.max(axis=2) > 8); im = im[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    t = cv2.imread(str(target)); r = im.shape[1] / im.shape[0]; w = min(t.shape[1], round(t.shape[0] * r)); l = (t.shape[1] - w) // 2
    g = lambda x: cv2.GaussianBlur(cv2.cvtColor(cv2.resize(x, (90, 160)), cv2.COLOR_BGR2GRAY), (0, 0), 2).astype(np.float32).ravel()
    return float(np.corrcoef(g(im), g(t[:, l:l + w]))[0, 1])

def voice_print(video):
    """What a voice sounds like, for comparing takes: (pitch in semitones, tone colour in 20 bands). None if nobody speaks. Only loud frames count, so wind does not."""
    a = audio16k(video)
    if len(a) < 4000: return None
    X = np.lib.stride_tricks.sliding_window_view(a, 1024)[::256]; X = X - X.mean(1, keepdims=True); p = (X ** 2).mean(1); X = X[p > 0.1 * np.percentile(p, 95)]
    F = []; S = []
    for x in X:
        c = np.correlate(x, x, "full")[1023:]; k = 50 + int(np.argmax(c[50:270]))                      # 60 to 320 Hz
        if c[k] > 0.5 * c[0]: F.append(12 * np.log2(16000 / k / 100)); S.append(np.abs(np.fft.rfft(x * np.hanning(1024))) ** 2)
    if len(F) < 8: return None
    e = np.geomspace(150, 7000, 21) * 1024 / 16000; m = np.mean(S, 0); b = np.array([10 * np.log10(m[int(l):max(int(l) + 1, int(h))].mean() + 1e-9) for l, h in zip(e, e[1:])])
    return float(np.median(F)), b - b.mean()

def voice_gap(a, b):
    """0 = the same voice; about 1 = clearly another speaker or mood (3 semitones, or 6 dB of tone colour)."""
    return 1.0 if a is None or b is None else abs(a[0] - b[0]) / 3 + float(np.sqrt(((a[1] - b[1]) ** 2).mean())) / 6

def acting(video):
    """How much the subjects themselves move (the camera's own move is taken out). 0 = a photo with a zoom."""
    F = [cv2.cvtColor(cv2.resize(x, None, fx=320 / max(x.shape[:2]), fy=320 / max(x.shape[:2])), cv2.COLOR_BGR2GRAY) for x in fc.frames(str(video), 4)]; out = []
    for a, b in zip(F, F[1:]):
        fl = cv2.calcOpticalFlowFarneback(a, b, None, 0.5, 3, 21, 3, 5, 1.1, 0); h, w = a.shape; y, x = np.mgrid[0:h:8, 0:w:8].reshape(2, -1).astype(np.float32); d = fl[::8, ::8].reshape(-1, 2)
        M, _ = cv2.estimateAffinePartial2D(np.stack([x, y], 1), np.stack([x, y], 1) + d)
        if M is not None: out.append(float(np.percentile(np.linalg.norm(np.stack([x, y], 1) + d - (np.stack([x, y], 1) @ M[:, :2].T + M[:, 2]), axis=1), 95)))
    return float(np.mean(out)) if out else 0.0

def score_take(video, shot):
    if shot.get("target"):
        a = arrives(video, shot["target"])
        if a < 0.85: return -1, {"p10": round(a, 2), "verdict": "MISSES THE NEXT PICTURE"}, ""
    if shot.get("from_take"):                                   # the link: people may change behind the cover, so only the cover counts. Up to 0.55 finish.thicken can help
        h, k = hidden(video); return (-1 if h > 0.55 else 1 - h), {"p10": round(1 - h, 2), "verdict": f"COVERED, {h:.2f} still seen at frame {k}"}, ""
    if shot.get("host"):
        c = look_steady(video); r = {"p10": round(c, 2), "verdict": "HOST OK" if c >= 0.5 else "HOST SCENE CHANGES"}
        if c < 0.5: return -1, r, ""
    else: r = fc.check(str(video), fps=6)
    v = r["verdict"]
    face = r.get("p10", 0.5 if v.startswith("NO CLEAR") else 0)
    if v == "FACE CHANGES": return -1, r, ""
    s = face; said = ""
    if shot.get("line"):
        last = shot.get("last")                              # the closing shot has no picture after it: the line must fit on screen
        said = heard(video, shot["show"] if last else None)
        want, got = _words(shot["line"]), _words(said)
        if last and want[-1] not in got[-2:]: return -1, r, said     # last word cut off
        sm = difflib.SequenceMatcher(None, want, got)
        hit = sum(b.size for b in sm.get_matching_blocks())
        if hit < 0.7 * len(want): return -1, r, said           # the line is not clearly spoken
        if len(got) - hit > max(2, len(want) // 2): return -1, r, said   # extra words spoken (e.g. the prompt read aloud)
        s += hit / max(len(want), len(got))
    return s, r, said

def best_takes(cfg, takes):
    """Returns {shot: (file, info)}; a shot with no passing take is missing (quality gate)."""
    ok = {}
    for s in cfg["shots"]:
        s["last"] = s["name"] == "s5" and bool(s.get("host")); L = []
        for f in takes.get(s["name"], []):
            sc, r, said = score_take(f, s); log("take", f.name, round(sc, 2), r.get("verdict"), repr(said)[:60])
            if sc >= 0: L.append([sc, f, r])
        if L and (s["kind"] == "quiet" or s.get("crop")) and not s.get("line"):       # a face that clearly holds (0.65) is good enough: then the take in which something happens wins
            m = [acting(x[1]) for x in L]
            for x, y in zip(L, m): x[0] = min(x[0], 0.65) + 0.4 * y / (max(m) or 1)
            log("acting", s["name"], {x[1].name[:5]: (round(y, 1), round(x[0], 2)) for x, y in zip(L, m)})
        if L: ok[s["name"]] = L
    out = {n: max(L, key=lambda x: x[0])[1:] for n, L in ok.items()}; talk = [s["name"] for s in cfg["shots"] if s.get("host") and s.get("line") and s["name"] in ok]
    if len(talk) > 1:                                             # every take has a slightly different voice: use the set that sounds like one narrator
        V = {x[1]: voice_print(x[1]) for n in talk for x in ok[n]}
        gap = lambda c: max(voice_gap(V[a[1]], V[b[1]]) for a, b in itertools.combinations(c, 2)) - 0.5 * sum(x[0] for x in c) / len(c)
        best = min(itertools.product(*[ok[n] for n in talk]), key=gap); out.update({n: x[1:] for n, x in zip(talk, best)})
        log("one voice", [x[1].name[:5] for x in best], "pitch", [V[x[1]] and round(100 * 2 ** (V[x[1]][0] / 12)) for x in best], "Hz")
    return {k: tuple(v) for k, v in out.items()}
