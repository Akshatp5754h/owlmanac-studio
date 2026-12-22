"""LTX-2.5: performs a scene from its chosen key frames, two takes per shot, one server per GPU."""
import importlib.util, json, os, sys, urllib.request
_here = os.path.dirname(os.path.abspath(__file__)); USER = os.environ.get("KAGGLE_USER", "akshatgogari")
if sys.argv[1].endswith(".json"): CFG = json.load(open(sys.argv[1], encoding="utf-8"))
else:
    _sp = importlib.util.spec_from_file_location("scene", os.path.join(_here, sys.argv[1] + ".py")); _m = importlib.util.module_from_spec(_sp); _sp.loader.exec_module(_m); CFG = dict(_m.CFG)
KEY = CFG["key"]; PREFIX = CFG.get("prefix", "owlmanac")

cells = []
cells.append("CFG = " + repr(CFG) + """
import os, sys, time, json, subprocess as sp, glob, shutil, traceback
from pathlib import Path
T0 = time.time(); W = Path('/kaggle/working'); os.chdir(W); times = {}
def lap(name, t): times[name] = round(time.time() - t, 1); print(f'[time] {name}: {times[name]}s  (total {(time.time()-T0)/60:.1f} min)', flush=True)
def sh(c, **k):
    r = sp.run(c, shell=True, capture_output=True, text=True, **k)
    if r.returncode: print('[cmd failed]', c[:140], (r.stdout + r.stderr)[-1500:], flush=True)
    return r
print(sh('nvidia-smi --query-gpu=name,memory.total --format=csv,noheader; free -g | head -2; df -h /tmp /kaggle/working | tail -2; python -c "import torch,diffusers,transformers;print(torch.__version__,diffusers.__version__,transformers.__version__)"').stdout)
t = time.time()
C = Path('/tmp/ComfyUI')
sh(f'git clone --depth 1 https://github.com/comfyanonymous/ComfyUI {C}; git clone --depth 1 https://github.com/city96/ComfyUI-GGUF {C}/custom_nodes/ComfyUI-GGUF')
sh(f"grep -v -i -E '^(torch|torchvision|torchaudio)([^a-z]|$)' {C}/requirements.txt > /tmp/req.txt; pip install -q -r /tmp/req.txt gguf 'huggingface_hub>=0.30' hf_transfer")
lap('install', t)
# model downloads run in the background while the stills are drawn
DL = '''
import os; os.environ['HF_HUB_ENABLE_HF_TRANSFER'] = '1'
import sys, shutil; from huggingface_hub import hf_hub_download as g
M = '/tmp/ComfyUI/models/'
for repo, f, sub, name in (
    ('unsloth/LTX-2.5-GGUF', 'distilled/ltx-2.5-22b-distilled-UD-Q4_K_XL.gguf', 'unet', 'ltx.gguf'),
    ('unsloth/LTX-2.5-GGUF', 'text_encoders/gemma4-12b-with-proj-ltx-2.5-bf16.safetensors', 'text_encoders', 'te.safetensors'),
    ('unsloth/LTX-2.5-GGUF', 'vae/ltx-2.5-video-vae-conv-bf16.safetensors', 'vae', 'vvae.safetensors'),
    ('unsloth/LTX-2.5-GGUF', 'vae/ltx-2.5-audio-vae-bf16.safetensors', 'vae', 'avae.safetensors'),
    ('unsloth/LTX-2.5-GGUF', 'latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors', 'latent_upscale_models', 'up.safetensors')):
    os.makedirs(M + sub, exist_ok=True); p = g(repo, f, cache_dir='/tmp/hf'); d = M + sub + '/' + name
    if not os.path.exists(d): os.symlink(os.path.realpath(p), d)
    print('ok', name, os.path.getsize(d) >> 20, 'MB', flush=True)
'''
open('/tmp/dl.py', 'w').write(DL); dl = sp.Popen([sys.executable, '/tmp/dl.py'], stdout=open('/tmp/dl.log', 'w'), stderr=sp.STDOUT); t_dl = time.time()
""")
cells.append("""PICK = CFG['pick']
found = {Path(p).name: p for p in glob.glob('/kaggle/input/**/still_*.png', recursive=True)}; print(sorted(found))
for n, a in PICK.items(): shutil.copy(found[a if isinstance(a, str) else f'still_{n}_{a}.png'], '/tmp/pick.png'); shutil.copy('/tmp/pick.png', f'start_{n}.png')
while dl.poll() is None:
    time.sleep(20); print('downloading', sh('du -sm /tmp/hf | cut -f1').stdout.strip(), 'MB', flush=True)
print('download exit', dl.returncode, open('/tmp/dl.log').read()[-500:]); lap('downloads', t_dl)
""")
cells.append("""# ---- performance: LTX-2.5 distilled, picture and synced sound in one pass ----
import urllib.request, random
def api(path, data=None, port=8188):
    q = urllib.request.Request(f'http://127.0.0.1:{port}' + path, data=json.dumps(data).encode() if data else None, headers={'Content-Type': 'application/json'})
    try: return json.loads(urllib.request.urlopen(q, timeout=60).read())
    except urllib.error.HTTPError as e: return {'http_error': e.read().decode()[:3000]}
os.makedirs(C / 'input', exist_ok=True)
for p in glob.glob('start_*.png'): shutil.copy(p, C / 'input')
PORTS = [8188, 8189]; SRV = {}
def boot(n):
    env = dict(os.environ, CUDA_VISIBLE_DEVICES=str(n)); os.makedirs(f'/tmp/u{n}', exist_ok=True); os.makedirs(f'/tmp/t{n}', exist_ok=True)
    SRV[n] = sp.Popen([sys.executable, 'main.py', '--listen', '127.0.0.1', '--port', str(PORTS[n]), '--disable-auto-launch', '--disable-pinned-memory', '--output-directory', str(W / 'raw'), '--temp-directory', f'/tmp/t{n}', '--user-directory', f'/tmp/u{n}', '--database-url', f'sqlite:////tmp/c{n}.db'], cwd=C, env=env, stdout=open(f'comfy{n}.log', 'w'), stderr=sp.STDOUT)
    for _ in range(90):
        try: return api('/object_info', port=PORTS[n])
        except Exception: time.sleep(4)
    print('SERVER', n, 'DID NOT START', open(f'comfy{n}.log').read()[-3000:], flush=True); return {}
INFO = boot(0); INFO1 = boot(1)

class G(dict):
    def add(self, cls, *widgets, **links):
        \"\"\"links: explicit inputs. widgets: values for the remaining plain inputs, in the node's own order.\"\"\"
        spec = INFO[cls]['input']; names = list(spec.get('required', {})) + list(spec.get('optional', {})); ins = dict(links); w = list(widgets)
        for n in names:
            if n in ins or not w: continue
            kind = (spec.get('required', {}).get(n) or spec.get('optional', {}).get(n))[0]
            if isinstance(kind, list) or kind in ('INT', 'FLOAT', 'STRING', 'BOOLEAN', 'COMBO', 'COMFY_DYNAMICCOMBO_V3'): ins[n] = w.pop(0)
        i = str(len(self) + 1); self[i] = {'class_type': cls, 'inputs': ins}; return i
def shot_graph(s, img, seed, tag, width=1280, height=704):
    g = G(); L = lambda i, k=0: [i, k]; width, height = s.get('ltx_size', (width, height))
    te = g.add('CLIPLoader', 'te.safetensors', 'ltxv'); vv = g.add('VAELoader', 'vvae.safetensors'); av = g.add('VAELoader', 'avae.safetensors'); unet = g.add('UnetLoaderGGUF', 'ltx.gguf')
    pos = g.add('CLIPTextEncode', clip=L(te), text=s['move']); neg = g.add('CLIPTextEncode', clip=L(te), text='video game, cartoon, illustration, plastic skin, distorted hands, morphing face, subtitles, text, watermark')
    con = g.add('LTXVConditioning', positive=L(pos), negative=L(neg), frame_rate=24.0)
    im = g.add('LoadImage', image=img); pre = g.add('LTXVPreprocess', 18, image=L(im))
    lat = g.add('EmptyLTXVLatentVideo', width=width // 2, height=height // 2, length=s['frames'], batch_size=1)
    lv = g.add('LTXVImgToVideoInplace', vae=L(vv), image=L(pre), latent=L(lat), strength=1.0, bypass=False)
    la = g.add('LTXVEmptyLatentAudio', frames_number=s['frames'], frame_rate=24, batch_size=1, audio_vae=L(av)); avl = g.add('LTXVConcatAVLatent', video_latent=L(lv), audio_latent=L(la))
    gd = g.add('LTXVDualCFGGuider', 1.0, 1.0, model=L(unet), positive=L(con, 0), negative=L(con, 1)); smp = g.add('KSamplerSelect', 'euler_ancestral')
    s1 = g.add('SamplerCustomAdvanced', noise=L(g.add('RandomNoise', noise_seed=seed)), guider=L(gd), sampler=L(smp), sigmas=L(g.add('ManualSigmas', '1.0, 0.99375, 0.9875, 0.98125, 0.975, 0.909375, 0.725, 0.421875, 0.0')), latent_image=L(avl))
    sep = g.add('LTXVSeparateAVLatent', av_latent=L(s1)); upm = g.add('LatentUpscaleModelLoader', 'up.safetensors')
    up = g.add('LTXVLatentUpsampler', samples=L(sep, 0), upscale_model=L(upm), vae=L(vv)); lv2 = g.add('LTXVImgToVideoInplace', vae=L(vv), image=L(pre), latent=L(up), strength=1.0, bypass=False)
    av2 = g.add('LTXVConcatAVLatent', video_latent=L(lv2), audio_latent=L(sep, 1))
    s2 = g.add('SamplerCustomAdvanced', noise=L(g.add('RandomNoise', noise_seed=42)), guider=L(gd), sampler=L(smp), sigmas=L(g.add('ManualSigmas', '0.85, 0.7250, 0.4219, 0.0')), latent_image=L(av2))
    fin = g.add('LTXVSeparateAVLatent', av_latent=L(s2)); dec = g.add('VAEDecodeTiled', 512, 64, 64, 16, samples=L(fin, 0), vae=L(vv)); aud = g.add('LTXVAudioVAEDecode', samples=L(fin, 1), audio_vae=L(av))
    vid = g.add('CreateVideo', images=L(dec), audio=L(aud), fps=24.0); g.add('SaveVideo', tag, 'auto', 'auto', video=L(vid)); return g
import threading, queue
jobs = queue.Queue()
for take in range(1, CFG.get('takes', 2) + 1):
    for sh_ in sorted(CFG['shots'], key=lambda x: -x['frames']): jobs.put((sh_, take))
READING = threading.Lock()                               # only one server reads the 25 GB direction model at a time
def unets(n): return sum(l.rstrip().endswith('Requested to load LTXAV') for l in open(f'comfy{n}.log', errors='ignore'))
def worker(n):
    while True:
        try: sc, take = jobs.get_nowait()
        except queue.Empty: return
        t = time.time(); tag = f"{sc['name']}_t{take}"; held = False; ok = False
        try:
            READING.acquire(); held = True
            if SRV[n].poll() is not None or getattr(SRV[n], 'used', 0): SRV[n].terminate(); SRV[n].wait(); boot(n)   # fresh server per shot: memory never piles up
            SRV[n].used = 1; before = unets(n)
            q = api('/prompt', {'prompt': shot_graph(sc, f"start_{sc['name']}.png", 1000 * take + sc['seed'], tag)}, port=PORTS[n]); print(f'gpu{n}', tag, str(q)[:600], flush=True)
            while 'prompt_id' in q:
                time.sleep(5)
                if held and (unets(n) > before or time.time() - t > 600): READING.release(); held = False
                h = api('/history/' + q['prompt_id'], port=PORTS[n])
                if q['prompt_id'] in h:
                    st = h[q['prompt_id']]['status']; ok = st.get('status_str') == 'success'
                    for m in st.get('messages', []):
                        if m[0] == 'execution_error': print('ERROR', tag, m[1].get('node_type'), str(m[1].get('exception_message'))[:1200], flush=True)
                    break
        except Exception as e: print('PROBLEM', tag, repr(e)[:300], 'server exit code', SRV[n].poll(), flush=True)
        finally:
            if held: READING.release()
        lap(f'gpu{n} {tag} ' + ('ok' if ok else 'FAILED'), t); print(sh('free -g | sed -n 2p').stdout, flush=True)
        if not ok and sc.setdefault(f'retry{take}', 0) < 2: sc[f'retry{take}'] += 1; jobs.put((sc, take))
if INFO:
    T = [threading.Thread(target=worker, args=(n,)) for n in (0, 1) if n == 0 or INFO1]
    [x.start() for x in T]; [x.join() for x in T]
    if not jobs.empty(): worker(0)
for x in SRV.values(): x.terminate()
""")
cells.append("""# ---- 10-second preview cut ----
clips = [sorted(glob.glob(f"raw/{s['name']}_t1*.mp4"))[-1] for s in CFG['shots'] if glob.glob(f"raw/{s['name']}_t1*.mp4")]; print(clips)
if clips:
    a = []; f = ''
    for i, c in enumerate(clips): a += ['-i', c]; f += f'[{i}:v]settb=AVTB,fps=24[v{i}];[{i}:a]aresample=48000,afade=in:d=0.04[a{i}];'
    f += ''.join(f'[v{i}][a{i}]' for i in range(len(clips))) + f'concat=n={len(clips)}:v=1:a=1[v][a]'
    r = sp.run(['ffmpeg', '-v', 'error', '-y'] + a + ['-filter_complex', f, '-map', '[v]', '-map', '[a]', '-t', '10', '-c:v', 'libx264', '-crf', '14', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '256k', 'preview_10s.mp4'], capture_output=True, text=True); print(r.stderr[-800:])
json.dump(times, open('times.json', 'w'), indent=1); print(json.dumps(times, indent=1))
""")
for i, c in enumerate(cells): compile(c, f"cell{i}", "exec")
print("ok", sum(s["frames"] for s in CFG["shots"]) / 24, "seconds")
if "--push" in sys.argv:
    nb = {"nbformat": 4, "nbformat_minor": 5, "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"}},
          "cells": [{"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": c} for c in cells]}
    body = {"slug": f"{USER}/{PREFIX}-perform-{KEY}", "newTitle": f"{PREFIX}-perform-{KEY}", "text": json.dumps(nb), "language": "python", "kernelType": "notebook",
            "isPrivate": True, "enableGpu": True, "enableTpu": False, "enableInternet": True, "datasetDataSources": [],
            "competitionDataSources": [], "kernelDataSources": CFG.get("stills_from") or [f"{USER}/{PREFIX}-stills-{KEY}"], "modelDataSources": [], "categoryIds": [], "machineShape": "NvidiaTeslaT4"}
    tok = open(os.path.expanduser(os.path.join("~", ".kaggle", "access_token"))).read().strip()
    req = urllib.request.Request("https://www.kaggle.com/api/v1/kernels/push", data=json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"})
    print(urllib.request.urlopen(req, timeout=120).read().decode()[:400])
