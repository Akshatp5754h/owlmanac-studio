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

def out_size(cfg): return (1080, 1920) if cfg.get("aspect") == "9:16" else (1920, 1080)

def upscale(src, dst, ow=1920, out_h=1080, need=10**6):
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
    k = max(ow / W0, out_h / H0); sw, sh = max(ow, round(W0 * k)), max(out_h, round(H0 * k))   # scale to cover without stretching,
    x0, y0 = (sw - ow) // 2, (sh - out_h) // 2               # then centre-crop, so LTX and Wan shots join
    rd = subprocess.Popen([FF, "-v", "error", "-i", str(src), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    wr = subprocess.Popen([FF, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{ow}x{out_h}", "-r", "24", "-i", "-",
                           "-c:v", "libx264", "-preset", "medium", "-crf", "15", "-pix_fmt", "yuv420p", str(dst)], stdin=subprocess.PIPE)
    n = 0
    with torch.inference_mode():
        while True:
            b = rd.stdout.read(W0 * H0 * 3)
            if len(b) < W0 * H0 * 3 or n >= need: break
            x = torch.frombuffer(bytearray(b), dtype=torch.uint8).view(H0, W0, 3).permute(2, 0, 1)[None].float() / 255
            y = torch.nn.functional.interpolate(_model(x), size=(sh, sw), mode="area").clamp(0, 1)[..., y0:y0 + out_h, x0:x0 + ow]
            wr.stdin.write((y[0].permute(1, 2, 0) * 255).round().byte().numpy().tobytes()); n += 1
    rd.stdout.close(); rd.kill(); wr.stdin.close(); wr.wait(); return n

def silence(dst, seconds):
    run(["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", f"{seconds + 1:.2f}", "-c:a", "pcm_s16le", str(dst)])

def loudness(f):
    from .pick import audio16k
    a = audio16k(f); return 20 * np.log10(np.sqrt(float((a ** 2).mean())) + 1e-6) if len(a) else -120.0

def air(src, dst, seconds, level=-29.0):
    """The background under the whole film: the sound of the story shot, evened out and brought to a level one can hear, over soft moving air.
    LTX films a quiet scene almost silently (-57 dB in run 8), and then the film sounded broken wherever the owl did not speak."""
    import wave
    from .pick import audio16k
    n = int(seconds * 16000); rng = np.random.default_rng(7); db = lambda x: 20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-6)
    def band(x, lo, hi):
        F = np.fft.rfft(x); fr = np.fft.rfftfreq(len(x), 1 / 16000); return np.fft.irfft(F * (1 / (1 + (lo / np.maximum(fr, 1)) ** 4)) * (1 / (1 + (fr / hi) ** 4)), len(x))
    F = np.fft.rfft(rng.standard_normal(n)); fr = np.maximum(np.fft.rfftfreq(n, 1 / 16000), 20); wind = band(np.fft.irfft(F / fr ** 0.8, n), 90, 1500)
    slow = np.interp(np.arange(n), np.linspace(0, n, 9), rng.uniform(0.55, 1.0, 9)); wind *= slow; out = wind * 10 ** ((level - 3 - db(wind)) / 20)
    a = audio16k(src) if src else np.zeros(0)
    if len(a) > 8000 and db(a) > -65:
        a = np.concatenate([a, a[::-1]]); a = band(np.tile(a, n // len(a) + 1)[:n], 90, 3500); w = 4000      # there and back again, so the loop has no seam
        env = np.sqrt(np.convolve(a ** 2, np.ones(w) / w, "same")) + 1e-5; a = a / np.maximum(env, env.mean() * 0.3); out += a * 10 ** ((level - 3 - db(a)) / 20)
    out = np.clip(out, -0.3, 0.3)
    with wave.open(str(dst), "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes((out * 32767).astype(np.int16).tobytes())
    return str(dst)

def edit(cfg, chosen, work, length):
    """Builds the cut plan from the chosen takes and renders the film (actors/cut.py). Returns the film path."""
    work = pathlib.Path(work); clips = []; bed = None; t = 0; voice = []; told = cfg["shots"][0].get("host")
    for s in cfg["shots"]:
        f, _ = chosen[s["name"]]; base = f
        if s.get("show") == 0:                                     # the owl is only heard: its line starts just before the next picture
            voice.append({"file": str(f), "at": round(t + 0.1, 2), "out": s["seconds"], "shot": s["name"]}); continue
        if s["kind"] == "action": base = work / f"{s['name']}_24.mp4"; to24(f, base)
        up = work / f"{s['name']}_up.mp4"
        if not (up.exists() and up.stat().st_size > 10000 and not os.environ.get("REUPSCALE")):
            log("upscale", s["name"], upscale(base, up, *out_size(cfg), need=round((s.get("show", s["seconds"]) + 0.8) * 24)), "frames")
        aud = f if probe(f) else None
        if aud is None: aud = work / f"{s['name']}_sil.wav"; silence(aud, s["seconds"])
        elif bed is None and not s.get("line"): bed = len(clips)   # never a talking shot: its voice would echo under the whole film
        dur = min(s.get("show", s["seconds"]), length - t)
        if dur < 0.8: break
        c = {"file": str(up), "audio": str(aud), "in": 0.0, "out": round(dur, 2), "gain": 0}
        if s.get("host"): c["aout"] = s["seconds"]                 # the owl keeps narrating over the next picture
        elif cfg["shots"][0].get("host"): c["gain"] = round(max(-20, min(22, -32 - loudness(aud))), 1) if probe(f) else 0   # story sound: clearly there, but under the voice (about -18 dB)
        if told and clips: c["join"] = "back" if s.get("host") else "into" if clips[-1].get("owl") else "same" if cfg["shots"][1].get("ends_on") else "flow"
        c["owl"] = bool(s.get("host")); c["shot"] = s["name"]; clips.append(c); t += dur
    if voice and clips[-1].get("owl"):                             # the middle line ends just before the owl is back and speaks again
        end = t - (clips[-1]["out"] - clips[-1]["in"]); first = clips[0].get("aout", clips[0]["out"])
        for v in voice: v["at"] = round(max(first + 0.1, end - v["out"] - 0.05), 2); v["out"] = round(min(v["out"], end - v["at"]), 2)
    if told: under = air(clips[bed]["audio"] if bed is not None else None, work / "air.wav", length)
    plan = {"clips": clips, "bed": under if told else bed, "bed_db": 0 if told else -14, "voice": voice, "xfade": 0.7 if told else 0, "length": length,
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
    # Each talking shot is heard on its own and moved to its place in the film: on the full mix, whisper skipped the owl's last line.
    ws = []; t0 = 0.0
    cut = json.load(open(pathlib.Path(dst).parent / "cut.json", encoding="utf-8")); lines = {s["name"]: s.get("line") for s in cfg["shots"]}; heard_at = []
    for c in cut["clips"]: heard_at.append((t0, c["audio"], c.get("aout", c["out"]), c.get("shot"))); t0 += c["out"] - c["in"]
    heard_at += [(v["at"], v["file"], v["out"], v["shot"]) for v in cut.get("voice", [])]
    for at, snd, upto, name in sorted(heard_at):
        if lines.get(name):
            a = audio16k(snd)[:int(upto * 16000)]
            segs, _ = whisper().transcribe(a, word_timestamps=True, vad_filter=False)
            got = [(at + w.start, at + w.end) for sg in segs if sg.no_speech_prob <= 0.6 for w in sg.words or []]; say = lines[name].split(); m = len(got)
            if m: ws += [(got[i][0], got[i][1], x.upper()) for i, x in enumerate(say)] if m == len(say) else spread(got[0][0], got[-1][1], say)      # times from what is heard, words from the script
    ends = [min(w[1] + 0.15, n[0]) for w, n in zip(ws, ws[1:])] + [w[1] + 0.15 for w in ws[-1:]]   # one word on screen at a time
    ev = [f"Dialogue: 0,{_ts(w[0])},{_ts(e)},W,,0,0,0,,{w[2]}" for w, e in zip(ws, ends)]
    W, H = out_size(cfg); size, low = (112, 560) if H > W else (86, 120)      # Shorts: stay above the title and buttons YouTube draws over the video
    ass = pathlib.Path(dst).with_suffix(".ass")
    ass.write_text("[Script Info]\nScriptType: v4.00+\nPlayResX: " f"{W}\nPlayResY: {H}\n\n[V4+ Styles]\n"
                   "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginV\n"
                   f"Style: W,DejaVu Sans,{size},&H00FFFFFF,&H00000000,&H64000000,1,1,5,2,2,{low}\n\n[Events]\n"
                   "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n" + "\n".join(ev), encoding="utf-8")
    sub = str(ass).replace("\\", "/").replace(":", "\\:")
    run(["-i", str(film), "-vf", f"ass='{sub}'", "-c:v", "libx264", "-crf", "16", "-preset", "slow", "-c:a", "copy", "-movflags", "+faststart", str(dst)])
    return dst

def spread(a, b, say):
    """The words of a line shared out over its time, longer words longer (when a different number of words was heard)."""
    n = [len(x) + 2 for x in say]; at = [a + (b - a) * sum(n[:i]) / sum(n) for i in range(len(n) + 1)]; return [(at[i], at[i + 1], x.upper()) for i, x in enumerate(say)]

def _ts(t): return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"

def thumbnail(film, title, dst):
    """Sharpest frame with a face, title in big letters; 1280x720, or 1080x1920 for a vertical film."""
    import cv2
    from PIL import Image, ImageDraw, ImageFont
    cap = cv2.VideoCapture(str(film)); best, bs = None, -1; i = 0
    import sys as _s; _s.path.insert(0, str(ROOT / "actors")); import facecheck as fc
    while True:
        ok, fr = cap.read()
        if not ok: break
        if i % 6 == 0:
            k = 960 / max(fr.shape[:2]); sm = cv2.resize(fr, None, fx=k, fy=k); fc.DET.setInputSize((sm.shape[1], sm.shape[0])); _, F = fc.DET.detect(sm)
            sc = cv2.Laplacian(cv2.cvtColor(sm, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var() + (5000 * max(f[2] for f in F) / 960 if F is not None and len(F) else 0)
            if sc > bs: best, bs = fr, sc
        i += 1
    im = Image.fromarray(cv2.cvtColor(best, cv2.COLOR_BGR2RGB)); TW, TH = (1080, 1920) if im.height > im.width else (1280, 720); im = im.resize((TW, TH))
    d = ImageDraw.Draw(im); words = title.upper()
    try: font = ImageFont.truetype("DejaVuSans-Bold.ttf", 92)
    except OSError:
        try: font = ImageFont.truetype("arialbd.ttf", 92)
        except OSError: font = ImageFont.load_default()
    lines = textwrap.wrap(words, 16)[:3]; y = TH - (560 if TH > TW else 60) - 105 * len(lines)
    for ln in lines:
        w = d.textlength(ln, font=font); d.text(((TW - w) / 2, y), ln, font=font, fill="white", stroke_width=7, stroke_fill="black"); y += 105
    im.save(dst, quality=92); return dst
