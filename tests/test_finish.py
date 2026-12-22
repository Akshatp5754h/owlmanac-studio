"""Local test of the CPU stages on real takes from earlier runs: take picking, 16->24 fps, CPU upscale, edit, captions, thumbnail."""
import sys, time, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from studio import log, pick, finish
R = pathlib.Path(__file__).resolve().parents[2] / "renders"
cfg = {"shots": [
    {"name": "run", "kind": "quiet", "seconds": 2.6, "line": ""},
    {"name": "leap", "kind": "action", "seconds": 2.4, "line": ""},
    {"name": "line", "kind": "speech", "seconds": 2.1, "line": "Not today."},
    {"name": "vault", "kind": "action", "seconds": 2.0, "line": ""}]}
takes = {"run": [R / "duo/c1_run_t1_00001_.mp4"], "leap": [R / "wan/c4_leap_t1_00001_.mp4"],
         "line": [R / "duo/c3_line_t1_00001_.mp4", R / "duo5/c5_hide_t1_00001_.mp4"],
         "vault": [R / "wan/c2_vault_t1_00001_.mp4", R / "wan2/v4big_t1_00001_.mp4"]}
work = pathlib.Path(__file__).resolve().parent.parent / "work" / "test"; work.mkdir(parents=True, exist_ok=True)
t = time.time(); chosen = pick.best_takes(cfg, takes); log("picked", {k: v[0].name for k, v in chosen.items()}, f"{time.time() - t:.0f}s")
cfg["shots"] = [s for s in cfg["shots"] if s["name"] in chosen]   # a real run drops the video instead
t = time.time(); film = finish.edit(cfg, chosen, work, 10); log("edit", f"{time.time() - t:.0f}s")
t = time.time(); final = finish.captions(film, cfg, work / "final.mp4"); log("captions", f"{time.time() - t:.0f}s")
finish.thumbnail(final, "She Jumped Anyway", work / "thumb.jpg"); log("done", final)
