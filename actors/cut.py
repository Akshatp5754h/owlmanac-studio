"""Edits chosen takes into one film: cut.py <plan.json> <out.mp4> [height]
plan: {"bed": index of the clip whose sound continues quietly under every cut (or null), "bed_db": -14,
       "clips": [{"file":..., "audio":(optional, original take when "file" is an upscaled copy), "in":0, "out":2.0, "gain":0,
                  "aout":(optional) sound runs to here, on over the next picture}], "xfade": seconds of crossfade between pictures (0 = hard cut), "grade": "ffmpeg video filters"}"""
import json, subprocess as sp, sys
from pathlib import Path
import imageio_ffmpeg
FF = imageio_ffmpeg.get_ffmpeg_exe(); plan = json.load(open(sys.argv[1], encoding="utf-8-sig")); out = sys.argv[2]; H = int(sys.argv[3]) if len(sys.argv) > 3 else 0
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
    # sound keeps its place against the picture; tiny fades hide the joins
    f.append(f"[{n + i}:a]atrim={a}:{a + ad},asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,volume={c.get('gain', 0)}dB,"
             f"afade=t=in:d=0.05,afade=t=out:st={ad - 0.06:.3f}:d=0.06,adelay={int(t * 1000)}|{int(t * 1000)}[a{i}]")
    amix.append(f"[a{i}]"); t += d
total = min(t, plan.get("length", 10.0))
if plan.get("bed") is not None:
    k = plan["bed"]; args += ["-stream_loop", "-1", "-i", clips[k].get("audio", clips[k]["file"])]
    f.append(f"[{2 * n}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{total},{'dynaudnorm=f=150:g=5:m=30,' if plan.get('bed_even') else ''}volume={plan.get('bed_db', -14)}dB,lowpass=f=1800,afade=t=in:d=0.3[bed]"); amix.append("[bed]")
if X and n > 1:
    last = "[v0]"
    for i in range(1, n):
        f.append(f"{last}[v{i}]xfade=transition=fade:duration={X}:offset={starts[i]:.3f}[x{i}]"); last = f"[x{i}]"
    f.append(f"{last}null[vc]")
else: f.append("".join(f"[v{i}]" for i in range(n)) + f"concat=n={n}:v=1:a=0[vc]")
f.append(f"[vc]{plan.get('grade', 'null')},trim=0:{total},fade=t=in:d=0.12,fade=t=out:st={total - 0.25}:d=0.25[v]")
f.append("".join(amix) + f"amix=inputs={len(amix)}:normalize=0:duration=longest,alimiter=limit=0.89,loudnorm=I=-15:LRA=11:TP=-1.5,atrim=0:{total},afade=t=out:st={total - 0.3}:d=0.3[a]")
r = sp.run([FF, "-v", "error", "-y"] + args + ["-filter_complex", ";".join(f), "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "slow", "-crf", str(plan.get("crf", 15)),
            "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-t", str(total), "-movflags", "+faststart", out], capture_output=True, text=True)
print(r.stderr[-1500:] or f"{Path(out).name}: {total:.2f}s, {Path(out).stat().st_size / 1e6:.1f} MB"); sys.exit(r.returncode)
