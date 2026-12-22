"""Automatic choices on CPU: best still per shot (face matches the cast portrait, sharp), best take per shot
(face stays the same person, spoken line is heard), and the quality gate (no passing take -> no video)."""
import sys, re, difflib, pathlib, subprocess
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

def _still_scores(folder, shot, chars):
    folder = pathlib.Path(folder); cands = sorted(folder.glob(f"still_{shot}_*.png"))
    if not cands: raise RuntimeError(f"no stills for {shot}")
    refs = [f for c in chars for f in _face_feat(cv2.imread(str(folder / f"ref_{c}.png")))[:1]]; out = {}
    for p in cands:
        img = cv2.imread(str(p)); s = 0.2 * min(cv2.Laplacian(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var() / 400, 1)
        if refs:
            faces = _face_feat(img)
            if not faces: s -= 0.5                           # a character shot whose face is missing or tiny
            else: s += np.mean([max(fc.REC.match(r, f, cv2.FaceRecognizerSF_FR_COSINE) for f in faces) for r in refs])
        if len(chars) == 1:                                      # run #8: one soldier in the script, two in the chosen picture
            try:
                if people(img) > 1: s -= 0.4
            except Exception as e: log("people count skipped", repr(e)[:120])
        out[p.name] = float(s)
    return out

def best_still(folder, shot, chars):
    sc = _still_scores(folder, shot, chars); b = max(sc, key=sc.get); log("still", shot, b, round(sc[b], 2)); return b

def best_pair(folder, a, b, chars_a, chars_b):
    """Connected scenes: picture k of b was drawn from picture k of a, so they must be chosen together."""
    A, B = _still_scores(folder, a, chars_a), _still_scores(folder, b, chars_b); k = lambda n: n.rsplit("_", 1)[1]
    best = max(((x, y) for x in A for y in B if k(x) == k(y)), key=lambda q: A[q[0]] + B[q[1]]); log("stills (connected)", best); return {a: best[0], b: best[1]}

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

def score_take(video, shot):
    if shot.get("target"):
        a = arrives(video, shot["target"])
        if a < 0.85: return -1, {"p10": round(a, 2), "verdict": "MISSES THE NEXT PICTURE"}, ""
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
    out = {}
    for s in cfg["shots"]:
        best = None; s["last"] = s["name"] == "s5" and bool(s.get("host"))
        for f in takes.get(s["name"], []):
            sc, r, said = score_take(f, s); log("take", f.name, round(sc, 2), r.get("verdict"), repr(said)[:60])
            if sc >= 0 and (best is None or sc > best[0]): best = (sc, f, r)
        if best: out[s["name"]] = (best[1], best[2])
    return out
