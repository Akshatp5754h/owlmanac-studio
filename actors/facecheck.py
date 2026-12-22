"""Automatic face-consistency check (CPU, OpenCV YuNet + SFace).
facecheck.py <video> [<video> ...] [--fps 4]
For each take: finds the biggest face in sampled frames, compares it with the face in the first frame
that has one. Prints min / median similarity, how often a face was found, and a verdict.
SFace cosine >= 0.363 means 'same person' in OpenCV's tests; we use stricter limits for film."""
import sys, os, json, subprocess, numpy as np, cv2
import imageio_ffmpeg
HERE = os.path.dirname(os.path.abspath(__file__)); FF = imageio_ffmpeg.get_ffmpeg_exe()
DET = cv2.FaceDetectorYN.create(os.path.join(HERE, "models", "yunet.onnx"), "", (320, 320), 0.7)
REC = cv2.FaceRecognizerSF.create(os.path.join(HERE, "models", "sface.onnx"), "")

def frames(path, fps):
    w = h = 960                                    # square canvas: wide and vertical films keep the same face size
    p = subprocess.run([FF, "-v", "error", "-i", path, "-vf", f"fps={fps},scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True)
    a = np.frombuffer(p.stdout, np.uint8); return a.reshape(-1, h, w, 3)

def frontal(f):
    """YuNet landmarks: right eye, left eye, nose, mouth corners. Skip turned or tilted heads: SFace cannot judge profiles."""
    rx, ry, lx, ly, nx, ny = f[4:10]; d = np.hypot(lx - rx, ly - ry)
    if d < 18: return False
    return abs((nx - (rx + lx) / 2) / d) < 0.38 and abs(ly - ry) / d < 0.35

def track(img, prev):
    """Follow one face: the detection nearest to where it was last time (first time: the biggest)."""
    DET.setInputSize((img.shape[1], img.shape[0])); _, F = DET.detect(img)
    if F is None or not len(F): return None
    if prev is None: return max(F, key=lambda r: r[2] * r[3])
    c = prev[:2] + prev[2:4] / 2
    f = min(F, key=lambda r: np.hypot(*(r[:2] + r[2:4] / 2 - c)))
    return f if np.hypot(*(f[:2] + f[2:4] / 2 - c)) < 1.2 * max(prev[2], f[2]) else None

def check(path, fps=4):
    Fs = frames(path, fps); prev = None; E = []; seen = 0
    for img in Fs:
        f = track(img, prev)
        if f is None: continue
        prev = f; seen += 1
        if f[2] >= 40 and frontal(f): E.append(REC.feature(REC.alignCrop(img, f)))
    name = os.path.basename(path)
    if len(E) < 3: return {"take": name, "faces": f"{len(E)}/{len(Fs)}", "verdict": "NO CLEAR FACE (cannot judge)"}
    ref = E[0]; s = np.array([REC.match(ref, e, cv2.FaceRecognizerSF_FR_COSINE) for e in E[1:]])
    lo, med = float(np.percentile(s, 10)), float(np.median(s))
    v = "OK" if lo >= 0.40 else "CHECK" if lo >= 0.25 else "FACE CHANGES"
    return {"take": name, "faces": f"{len(E)}/{len(Fs)}", "p10": round(lo, 2), "median": round(med, 2), "verdict": v}

if __name__ == "__main__":
    a = sys.argv[1:]; fps = 4
    if "--fps" in a: i = a.index("--fps"); fps = float(a[i + 1]); del a[i:i + 2]
    for p in a: print(json.dumps(check(p, fps)), flush=True)
