"""CPU part after filming: frame rate (Wan 16 -> 24 fps), upscale (Real-ESRGAN x4v3 on CPU), edit (actors/cut.py),
burned-in captions (faster-whisper word timings), thumbnail (best frame + title)."""
import os, sys, json, subprocess, pathlib, textwrap
import numpy as np
from . import ROOT, log, save_json
import imageio_ffmpeg
FF = imageio_ffmpeg.get_ffmpeg_exe()
ESRGAN_URL = "https://github.com/xinntao/Real-ESRGAN/releases/download/v0.2.5.0/realesr-general-x4v3.pth"
_model = None

def run(args):
    r = subprocess.run([FF, "-v", "error", "-y"] + args, capture_output=True, text=True)
    if r.returncode: raise RuntimeError(r.stderr[-800:])

def probe(f):
    r = subprocess.run([FF, "-i", str(f)], capture_output=True, text=True).stderr
    return "Audio:" in r

def to24(src, dst):
    """Wan makes 16 fps: motion-compensated interpolation to 24 fps (ffmpeg, CPU)."""
    run(["-i", str(src), "-vf", "minterpolate=fps=24:mi_mode=mci:mc_mode=aobmc:vsbmc=1", "-c:v", "libx264", "-crf", "14", "-pix_fmt", "yuv420p", str(dst)])

def upscale(src, dst, out_h=1080):
    """Real-ESRGAN realesr-general-x4v3 (BSD-3) on CPU, frame by frame, streamed through ffmpeg. No sound in the output."""
    global _model
    import torch, urllib.request
    from spandrel import ModelLoader
    if _model is None:
        p = ROOT / "work" / "x4v3.pth"; p.parent.mkdir(parents=True, exist_ok=True)
        if not p.exists(): urllib.request.urlretrieve(ESRGAN_URL, p)
        _model = ModelLoader().load_from_file(str(p)).model.eval(); torch.set_num_threads(max(1, __import__("os").cpu_count()))
    info = subprocess.run([FF, "-i", str(src)], capture_output=True, text=True).stderr
    import re; W0, H0 = map(int, re.search(r", (\d{3,4})x(\d{3,4})", info).groups())
    ow = round(out_h * 16 / 9 / 2) * 2                       # every clip exactly 16:9 so LTX and Wan shots join
    sw = max(ow, round(W0 * out_h / H0)); x0 = (sw - ow) // 2  # scale to cover, then centre-crop
    rd = subprocess.Popen([FF, "-v", "error", "-i", str(src), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    wr = subprocess.Popen([FF, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{ow}x{out_h}", "-r", "24", "-i", "-",
                           "-c:v", "libx264", "-preset", "medium", "-crf", "15", "-pix_fmt", "yuv420p", str(dst)], stdin=subprocess.PIPE)
    n = 0
    with torch.inference_mode():
        while True:
            b = rd.stdout.read(W0 * H0 * 3)
            if len(b) < W0 * H0 * 3: break
            x = torch.frombuffer(bytearray(b), dtype=torch.uint8).view(H0, W0, 3).permute(2, 0, 1)[None].float() / 255
            y = torch.nn.functional.interpolate(_model(x), size=(out_h, sw), mode="area").clamp(0, 1)[..., x0:x0 + ow]
            wr.stdin.write((y[0].permute(1, 2, 0) * 255).round().byte().numpy().tobytes()); n += 1
    wr.stdin.close(); wr.wait(); return n

def silence(dst, seconds):
    run(["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{seconds + 1:.2f}", "-c:a", "pcm_s16le", str(dst)])

def edit(cfg, chosen, work, length):
    """Builds the cut plan from the chosen takes and renders the film (actors/cut.py). Returns the film path."""
    work = pathlib.Path(work); clips = []; bed = None; t = 0
    for s in cfg["shots"]:
        f, _ = chosen[s["name"]]; base = f
        if s["kind"] == "action": base = work / f"{s['name']}_24.mp4"; to24(f, base)
        up = work / f"{s['name']}_up.mp4"
        if not (up.exists() and up.stat().st_size > 10000 and not os.environ.get("REUPSCALE")):
            log("upscale", s["name"], upscale(base, up), "frames")
        aud = f if probe(f) else None
        if aud is None: aud = work / f"{s['name']}_sil.wav"; silence(aud, s["seconds"])
        elif bed is None: bed = len(clips)
        dur = min(s["seconds"], length - t)
        if dur < 0.8: break
        clips.append({"file": str(up), "audio": str(aud), "in": 0.0, "out": round(dur, 2), "gain": 0}); t += dur
    plan = {"clips": clips, "bed": bed, "bed_db": -14, "length": length,
            "grade": "eq=contrast=1.04:saturation=1.04,vignette=PI/6,noise=alls=4:allf=t"}
    save_json(work / "cut.json", plan); film = work / "film.mp4"
    r = subprocess.run([sys.executable, str(ROOT / "actors" / "cut.py"), str(work / "cut.json"), str(film)], capture_output=True, text=True)
    log("cut", (r.stdout + r.stderr).strip()[-300:])
    if r.returncode: raise RuntimeError("cut failed")
    return film

def captions(film, cfg, dst):
    """Big, centred, word-timed captions for spoken lines (most Shorts are watched muted)."""
    from faster_whisper import WhisperModel
    if not any(s.get("line") for s in cfg["shots"]):
        import shutil; shutil.copy(film, dst); return dst
    from .pick import whisper, audio16k
    segs, _ = whisper().transcribe(audio16k(film), word_timestamps=True, vad_filter=True)
    ev = []
    for sg in segs:
        if sg.no_speech_prob > 0.6: continue
        for w in sg.words or []:
            ev.append(f"Dialogue: 0,{_ts(w.start)},{_ts(w.end + 0.15)},W,,0,0,0,,{w.word.strip().upper()}")
    ass = pathlib.Path(dst).with_suffix(".ass")
    ass.write_text("[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\n\n[V4+ Styles]\n"
                   "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginV\n"
                   "Style: W,DejaVu Sans,86,&H00FFFFFF,&H00000000,&H64000000,1,1,5,2,2,120\n\n[Events]\n"
                   "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n" + "\n".join(ev), encoding="utf-8")
    sub = str(ass).replace("\\", "/").replace(":", "\\:")
    run(["-i", str(film), "-vf", f"ass='{sub}'", "-c:v", "libx264", "-crf", "16", "-preset", "slow", "-c:a", "copy", "-movflags", "+faststart", str(dst)])
    return dst

def _ts(t): return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"

def thumbnail(film, title, dst):
    """Sharpest frame with a face, title in big letters, 1280x720 JPEG."""
    import cv2
    from PIL import Image, ImageDraw, ImageFont
    cap = cv2.VideoCapture(str(film)); best, bs = None, -1; i = 0
    import sys as _s; _s.path.insert(0, str(ROOT / "actors")); import facecheck as fc
    while True:
        ok, fr = cap.read()
        if not ok: break
        if i % 6 == 0:
            sm = cv2.resize(fr, (960, 540)); fc.DET.setInputSize((960, 540)); _, F = fc.DET.detect(sm)
            sc = cv2.Laplacian(cv2.cvtColor(sm, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var() + (5000 * max(f[2] for f in F) / 960 if F is not None and len(F) else 0)
            if sc > bs: best, bs = fr, sc
        i += 1
    im = Image.fromarray(cv2.cvtColor(best, cv2.COLOR_BGR2RGB)).resize((1280, 720))
    d = ImageDraw.Draw(im); words = title.upper()
    try: font = ImageFont.truetype("DejaVuSans-Bold.ttf", 92)
    except OSError:
        try: font = ImageFont.truetype("arialbd.ttf", 92)
        except OSError: font = ImageFont.load_default()
    lines = textwrap.wrap(words, 16)[:2]; y = 720 - 60 - 105 * len(lines)
    for ln in lines:
        w = d.textlength(ln, font=font); d.text(((1280 - w) / 2, y), ln, font=font, fill="white", stroke_width=7, stroke_fill="black"); y += 105
    im.save(dst, quality=92); return dst
