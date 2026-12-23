"""Edits chosen takes into one film: cut.py <plan.json> <out.mp4> [height]
plan: {"bed": index of the clip whose sound continues quietly under every cut (or null), "bed_db": -14,
       "clips": [{"file":..., "audio":(optional, original take when "file" is an upscaled copy), "in":0, "out":2.0, "gain":0,
                  "aout":(optional) sound runs to here, on over the next picture}], "xfade": seconds of crossfade between pictures (0 = hard cut), "grade": "ffmpeg video filters"}"""
import json, subprocess as sp, sys
from pathlib import Path
import imageio_ffmpeg
FF = imageio_ffmpeg.get_ffmpeg_exe(); plan = json.load(open(sys.argv[1], encoding="utf-8-sig")); out = sys.argv[2]; H = int(sys.argv[3]) if len(sys.argv) > 3 else 0

def join_pictures(clips, dst, X, fps=24):
    """Transitions that feel like one camera, not a cut:
    into = the camera pushes in on the owl's eyes and arrives, still moving, inside the story
    same = the camera move was FILMED from one picture to the next: nothing to join, only 4 frames hide the seam. The focus pull belongs to
           owl <-> story, where the storyteller hands over to another world; inside the story it looks wrong (user, 2026-12-22)
    flow = fallback for story scenes that were not filmed that way: melts into the next moment of the same scene
    back = the story settles and the camera eases back out to the owl
    Every join is also a focus pull: the old picture goes soft before the new one appears and the new one sharpens as it arrives,
    so there is never a sharp double exposure (a hand floating over the owl). Blended in linear light, as film does."""
    import re, numpy as np, cv2
    size = tuple(map(int, re.search(r", (\d{3,4})x(\d{3,4})", sp.run([FF, "-i", clips[0]["file"]], capture_output=True, text=True).stderr).groups())); W, H_ = size
    XF = round(X * fps); xf = lambda i: 4 if clips[i].get("join") == "same" else XF; PRE = round(0.55 * fps); lut = ((np.arange(256) / 255) ** 2.2).astype(np.float32)
    ease = lambda u: (lambda v: v * v * v * (v * (6 * v - 15) + 10))(min(max(u, 0), 1))
    def frames(c):
        p = sp.Popen([FF, "-v", "error", "-ss", str(c.get("in", 0)), "-i", c["file"], "-vf", f"fps={fps},scale={W}:{H_}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], stdout=sp.PIPE, stderr=sp.DEVNULL); last = None
        while True:
            b = p.stdout.read(W * H_ * 3)
            if len(b) == W * H_ * 3: last = np.frombuffer(b, np.uint8).reshape(H_, W, 3)
            yield last                                       # holds the last picture if a clip is a little short
    def zoom(im, z, cy):
        if abs(z - 1) < 1e-4: return im
        return cv2.warpAffine(im, np.float32([[z, 0, (1 - z) * W / 2], [0, z, (1 - z) * H_ * cy]]), (W, H_), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
    N = [round((c["out"] - c.get("in", 0)) * fps) for c in clips]
    def look(i, k):                                          # zoom of clip i at its own frame k: entering move x leaving move
        j = clips[i].get("join"); z = 1.0; tail = XF + round(0.5 * fps)
        if j == "into": z = 1 + 0.07 * (1 - (1 - min(k / tail, 1)) ** 3)
        elif j == "same": z = 1 + 0.07 * (1 - ease(k / max(N[i], 1)))      # carries on from the push-in and settles slowly
        elif j == "back": z = 1 + 0.12 * (1 - min(k / tail, 1)) ** 3
        nx = clips[i + 1].get("join") if i + 1 < len(clips) else None
        if nx == "into": z *= 1 + 0.38 * max(0, (k - (N[i] - PRE)) / (PRE + XF)) ** 2.2
        elif nx == "back": z *= 1 + 0.05 * ease((k - (N[i] - PRE)) / (PRE + XF))
        return z
    SOFT = {"into": 0.040, "back": 0.040, "flow": 0.026, "same": 0.0}; OUT = round(0.35 * fps); IN = round(0.45 * fps)
    def soften(im, s):                                       # lens blur, done small for speed; s = share of the picture width
        s *= W
        if s < 0.6: return im
        d = max(1, int(s / 4)); sm = cv2.resize(im, (W // d, H_ // d), interpolation=cv2.INTER_AREA) if d > 1 else im
        return cv2.resize(cv2.GaussianBlur(sm, (0, 0), s / d), (W, H_), interpolation=cv2.INTER_CUBIC) if d > 1 else cv2.GaussianBlur(im, (0, 0), s)
    def blur(i, k):                                          # focus of clip i at its frame k
        b = 0.0
        if i and k < XF + IN: b = SOFT[clips[i]["join"]] * (1 - ease((k - XF * 0.35) / (XF * 0.65 + IN)))
        if i + 1 < len(clips): b = max(b, SOFT[clips[i + 1]["join"]] * ease((k - (N[i] - OUT)) / (OUT + XF * 0.55)))
        return b
    wr = sp.Popen([FF, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H_}", "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "10", "-pix_fmt", "yuv420p", dst], stdin=sp.PIPE)
    prev = None
    for i, c in enumerate(clips):
        g = frames(c)
        for k in range(N[i]):
            im = soften(zoom(next(g), look(i, k), 0.36 if c.get("owl") else 0.45), blur(i, k))
            if prev and k < xf(i):
                old = soften(zoom(next(prev), look(i - 1, N[i - 1] + k), 0.36 if clips[i - 1].get("owl") else 0.45), blur(i - 1, N[i - 1] + k)); w = (k + 1) / (xf(i) + 1) if xf(i) < XF else ease((k + 1 - XF * 0.2) / (XF * 0.75))
                im = (((1 - w) * lut[old] + w * lut[im]) ** (1 / 2.2) * 255 + 0.5).astype(np.uint8)
            wr.stdin.write(im.tobytes())
        prev = g
    wr.stdin.close()
    if wr.wait(): raise SystemExit("joining the pictures failed")

clips = plan["clips"]; args = []; f = []; t = 0.0; amix = []
for i, c in enumerate(clips):
    args += ["-i", c["file"]]
for i, c in enumerate(clips):
    args += ["-i", c.get("audio", c["file"])]
n = len(clips); X = plan.get("xfade", 0); starts = []; scale = f"scale=-2:{H}:flags=lanczos," if H else ""
for i, c in enumerate(clips):
    a, b = c.get("in", 0), c["out"]; d = b - a
    pad = X if i < n - 1 else 0                                # extra picture under the crossfade; tpad covers a clip that is a little short
    f.append(f"[{i}:v]trim={a}:{b + pad},setpts=PTS-STARTPTS,{scale}fps=24,setsar=1,format=yuv420p,tpad=stop_mode=clone:stop_duration=1,trim=0:{d + pad:.3f},settb=AVTB[v{i}]")
    starts.append(t); ad = c.get("aout", b) - a
    fo = 0.06
    if X and not c.get("owl"): ad += X; fo = X            # its sound fades under the next picture
    # sound keeps its place against the picture; tiny fades hide the joins
    f.append(f"[{n + i}:a]atrim={a}:{a + ad},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,volume={c.get('gain', 0)}dB,"
             f"afade=t=in:d={0.5 if X and not c.get('owl') else 0.05},afade=t=out:st={ad - fo:.3f}:d={fo},adelay={int(t * 1000)}|{int(t * 1000)}[a{i}]")
    amix.append(f"[a{i}]"); t += d
total = min(t, plan.get("length", 10.0))
for q, v in enumerate(plan.get("voice", [])):                  # the storyteller heard over the pictures
    args += ["-i", v["file"]]; k = len([a for a in args if a == "-i"]) - 1
    f.append(f"[{k}:a]atrim=0:{v['out']},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,afade=t=in:d=0.04,afade=t=out:st={v['out'] - 0.1:.3f}:d=0.1,adelay={int(v['at'] * 1000)}|{int(v['at'] * 1000)}[vo{q}]"); amix.append(f"[vo{q}]")
if plan.get("bed") is not None:
    k = plan["bed"]; args += ["-stream_loop", "-1", "-i", k if isinstance(k, str) else clips[k].get("audio", clips[k]["file"])]      # a file of its own, or the sound of one clip
    f.append(f"[{len([a for a in args if a == '-i']) - 1}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{total},{'dynaudnorm=f=150:g=5:m=30,' if plan.get('bed_even') else ''}volume={plan.get('bed_db', -14)}dB,{'' if isinstance(k, str) else 'lowpass=f=1800,'}afade=t=in:d=0.3[bed]"); amix.append("[bed]")
if X and n > 1:
    joined = str(Path(out).with_suffix(".joined.mp4")); join_pictures(clips, joined, X); args += ["-i", joined]; pic = len([a for a in args if a == "-i"]) - 1
    f = [x for x in f if ":v]trim" not in x]; f.append(f"[{pic}:v]setsar=1,format=yuv420p[vc]")
else: f.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[vc]")
f.append(f"[vc]{plan.get('grade', 'null')},trim=0:{total},fade=t=in:d=0.12,fade=t=out:st={total - 0.25}:d=0.25[v]")
f.append("".join(amix) + f"amix=inputs={len(amix)}:normalize=0:duration=longest,alimiter=limit=0.89,loudnorm=I=-15:LRA=11:TP=-1.5,atrim=0:{total},afade=t=out:st={total - 0.3}:d=0.3[a]")
r = sp.run([FF, "-v", "error", "-y"] + args + ["-filter_complex", ";".join(f), "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "slow", "-crf", str(plan.get("crf", 15)),
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-t", str(total), "-movflags", "+faststart", out], capture_output=True, text=True)
print(r.stderr[-1500:] or f"{Path(out).name}: {total:.2f}s, {Path(out).stat().st_size / 1e6:.1f} MB"); sys.exit(r.returncode)
