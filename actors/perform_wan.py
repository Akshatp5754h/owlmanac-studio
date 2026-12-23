"""Research: Wan 2.2 I2V A14B (GGUF Q4 + 4-step Lightning LoRA) films the same stills as LTX, for a side-by-side realism test.
No sound (Wan makes none). perform_wan.py <scene> [--push]. Notebook: owlmanac-wan-<key>. Output raw/<shot>_t<take>_*.mp4 at 16 fps."""
import importlib.util, json, os, re, sys, urllib.request
_here = os.path.dirname(os.path.abspath(__file__)); USER = os.environ.get("KAGGLE_USER", "akshatgogari")
if sys.argv[1].endswith(".json"): CFG = json.load(open(sys.argv[1], encoding="utf-8"))
else:
    _sp = importlib.util.spec_from_file_location("scene", os.path.join(_here, sys.argv[1] + ".py")); _m = importlib.util.module_from_spec(_sp); _sp.loader.exec_module(_m); CFG = dict(_m.CFG)
KEY = CFG["key"]; PREFIX = CFG.get("prefix", "owlmanac")
for s in CFG["shots"]: s["move"] = re.sub(r"\s*Audio:.*$", "", s["move"])   # Wan has no sound

cells = []
cells.append("CFG = " + repr(CFG) + """
import os, sys, time, json, subprocess as sp, glob, shutil
from pathlib import Path
T0 = time.time(); W = Path('/kaggle/working'); os.chdir(W); times = {}
def lap(name, t): times[name] = round(time.time() - t, 1); print(f'[time] {name}: {times[name]}s  (total {(time.time()-T0)/60:.1f} min)', flush=True)
def sh(c, **k):
    r = sp.run(c, shell=True, capture_output=True, text=True, **k)
    if r.returncode: print('[cmd failed]', c[:140], (r.stdout + r.stderr)[-1500:], flush=True)
    return r
print(sh('nvidia-smi --query-gpu=name,memory.total --format=csv,noheader; free -g | head -2').stdout)
t = time.time(); C = Path('/tmp/ComfyUI')
sh(f'git clone --depth 1 https://github.com/comfyanonymous/ComfyUI {C}; git clone --depth 1 https://github.com/city96/ComfyUI-GGUF {C}/custom_nodes/ComfyUI-GGUF')
sh(f"grep -v -i -E '^(torch|torchvision|torchaudio)([^a-z]|$)' {C}/requirements.txt > /tmp/req.txt; pip install -q -r /tmp/req.txt gguf 'huggingface_hub>=0.30' hf_transfer")
lap('install', t)
DL = r'''
import os, re; os.environ['HF_HUB_ENABLE_HF_TRANSFER'] = '1'
from huggingface_hub import hf_hub_download as g, list_repo_files as ls
M = '/tmp/ComfyUI/models/'
def pick(repo, pat):
    hits = sorted(f for f in ls(repo) if re.search(pat, f, re.I)); print(repo, pat, '->', hits[:4], flush=True); return hits[0]
want = [('QuantStack/Wan2.2-I2V-A14B-GGUF', r'HighNoise.*Q4_K_M\\.gguf$', 'unet', 'hi.gguf'),
        ('QuantStack/Wan2.2-I2V-A14B-GGUF', r'LowNoise.*Q4_K_M\\.gguf$', 'unet', 'lo.gguf'),
        ('Comfy-Org/Wan-2.2', r'text_encoders/umt5_xxl_fp8.*\\.safetensors$', 'text_encoders', 'umt5.safetensors'),
        ('Comfy-Org/Wan-2.2', r'vae/wan_2\\.1_vae\\.safetensors$', 'vae', 'wanvae.safetensors'),
        ('Comfy-Org/Wan-2.2', r'loras/.*i2v.*lightx2v.*4steps.*high', 'loras', 'lhi.safetensors'),
        ('Comfy-Org/Wan-2.2', r'loras/.*i2v.*lightx2v.*4steps.*low', 'loras', 'llo.safetensors')]
for repo, pat, sub, name in want:
    os.makedirs(M + sub, exist_ok=True); p = g(repo, pick(repo, pat), cache_dir='/tmp/hf'); d = M + sub + '/' + name
    if not os.path.exists(d): os.symlink(os.path.realpath(p), d)
    print('ok', name, os.path.getsize(d) >> 20, 'MB', flush=True)
'''
open('/tmp/dl.py', 'w').write(DL); dl = sp.Popen([sys.executable, '/tmp/dl.py'], stdout=open('/tmp/dl.log', 'w'), stderr=sp.STDOUT); t_dl = time.time()
""")
cells.append("""PICK = CFG['pick']
found = {Path(p).name: p for p in glob.glob('/kaggle/input/**/still_*.png', recursive=True)}
for s in CFG['shots']:
    n = s['name']
    if s.get('ends_on'): e = PICK[s['ends_on']]; shutil.copy(found[e if isinstance(e, str) else f"still_{s['ends_on']}_{e}.png"], f'start_{n}_end.png')   # the picture this shot must arrive at
    if s.get('start_frame'):                                 # carries on from the last frame of a filmed take: [file name, frame number]
        import cv2
        v = cv2.VideoCapture(glob.glob('/kaggle/input/**/' + s['start_frame'][0], recursive=True)[0]); fr = None
        for _ in range(s['start_frame'][1] + 1):
            got, x = v.read()
            if not got: break
            fr = x
        cv2.imwrite(f'start_{n}.png', fr)
    elif s.get('crop'):                                        # starts INSIDE that picture (left, top, size as shares): same people and things, so nothing has to morph
        from PIL import Image
        im = Image.open(f'start_{n}_end.png').convert('RGB'); x, y, z = s['crop']; iw, ih = im.size
        im.crop((round(x * iw), round(y * ih), round((x + z) * iw), round((y + z) * ih))).resize((iw, ih), Image.LANCZOS).save(f'start_{n}.png')
    else: a = PICK[n]; shutil.copy(found[a if isinstance(a, str) else f'still_{n}_{a}.png'], f'start_{n}.png')
while dl.poll() is None: time.sleep(20)
print('download exit', dl.returncode, open('/tmp/dl.log').read()[-1500:]); lap('downloads', t_dl)
""")
cells.append("""import urllib.request, threading, queue
def api(path, data=None, port=8188):
    q = urllib.request.Request(f'http://127.0.0.1:{port}' + path, data=json.dumps(data).encode() if data else None, headers={'Content-Type': 'application/json'})
    try: return json.loads(urllib.request.urlopen(q, timeout=60).read())
    except urllib.error.HTTPError as e: return {'http_error': e.read().decode()[:3000]}
os.makedirs(C / 'input', exist_ok=True)
for p in glob.glob('start_*.png'): shutil.copy(p, C / 'input')
PORTS = [8188, 8189]; SRV = {}
def boot(n):
    env = dict(os.environ, CUDA_VISIBLE_DEVICES=str(n)); os.makedirs(f'/tmp/u{n}', exist_ok=True)
    SRV[n] = sp.Popen([sys.executable, 'main.py', '--listen', '127.0.0.1', '--port', str(PORTS[n]), '--disable-auto-launch', '--output-directory', str(W / 'raw'), '--user-directory', f'/tmp/u{n}', '--database-url', f'sqlite:////tmp/c{n}.db'], cwd=C, env=env, stdout=open(f'comfy{n}.log', 'w'), stderr=sp.STDOUT)
    for _ in range(90):
        try: return api('/object_info', port=PORTS[n])
        except Exception: time.sleep(4)
    print('SERVER', n, 'DID NOT START', open(f'comfy{n}.log').read()[-3000:], flush=True); return {}
INFO = boot(0); INFO1 = boot(1)
class G(dict):
    def add(self, cls, **ins):
        i = str(len(self) + 1); self[i] = {'class_type': cls, 'inputs': ins}; return i
NEG = 'cartoon, illustration, CGI, plastic skin, morphing face, changing face, distorted hands, extra limbs, deformed body, blurry, subtitles, text, watermark, static, frozen'
def shot_graph(s, img, seed, tag, w=832, h=464):
    g = G(); L = lambda i, k=0: [i, k]; S = s.get('steps', 4); w, h = s.get('wan_size') or s.get('size', (w, h))
    te = g.add('CLIPLoader', clip_name='umt5.safetensors', type='wan'); vae = g.add('VAELoader', vae_name='wanvae.safetensors')
    def expert(f, lora):
        u = g.add('UnetLoaderGGUF', unet_name=f); u = g.add('LoraLoaderModelOnly', model=L(u), lora_name=lora, strength_model=1.0)
        return g.add('ModelSamplingSD3', model=L(u), shift=5.0)
    hi = expert('hi.gguf', 'lhi.safetensors'); lo = expert('lo.gguf', 'llo.safetensors')
    pos = g.add('CLIPTextEncode', clip=L(te), text=s['move']); neg = g.add('CLIPTextEncode', clip=L(te), text=NEG)
    im = g.add('LoadImage', image=img)
    base = dict(positive=L(pos), negative=L(neg), vae=L(vae), width=w, height=h, length=s.get('wan_frames', 49), batch_size=1, start_image=L(im))
    if s.get('ends_on'): i2v = g.add('WanFirstLastFrameToVideo', **base, end_image=L(g.add('LoadImage', image=img.replace('.png', '_end.png'))))   # one continuous move from picture to picture
    else: i2v = g.add('WanImageToVideo', **base)
    k1 = g.add('KSamplerAdvanced', model=L(hi), add_noise='enable', noise_seed=seed, steps=S, cfg=1.0, sampler_name='euler', scheduler='simple',
               positive=L(i2v, 0), negative=L(i2v, 1), latent_image=L(i2v, 2), start_at_step=0, end_at_step=S // 2, return_with_leftover_noise='enable')
    k2 = g.add('KSamplerAdvanced', model=L(lo), add_noise='disable', noise_seed=seed, steps=S, cfg=1.0, sampler_name='euler', scheduler='simple',
               positive=L(i2v, 0), negative=L(i2v, 1), latent_image=L(k1), start_at_step=S // 2, end_at_step=S, return_with_leftover_noise='disable')
    dec = g.add('VAEDecode', samples=L(k2), vae=L(vae)); vid = g.add('CreateVideo', images=L(dec), fps=16.0)
    g.add('SaveVideo', video=L(vid), filename_prefix=tag, format='auto', codec='auto'); return g
jobs = queue.Queue()
for take in range(1, CFG.get('takes', 1) + 1):
    for s in CFG['shots']: jobs.put((s, take))
def worker(n):
    while True:
        try: sc, take = jobs.get_nowait()
        except queue.Empty: return
        t = time.time(); tag = f"{sc['name']}_t{take}"; ok = False
        try:
            q = api('/prompt', {'prompt': shot_graph(sc, f"start_{sc['name']}.png", 1000 * take + sc['seed'], tag)}, port=PORTS[n]); print(f'gpu{n}', tag, str(q)[:1500], flush=True)
            while 'prompt_id' in q:
                time.sleep(5); hh = api('/history/' + q['prompt_id'], port=PORTS[n])
                if q['prompt_id'] in hh:
                    st = hh[q['prompt_id']]['status']; ok = st.get('status_str') == 'success'
                    for m in st.get('messages', []):
                        if m[0] == 'execution_error': print('ERROR', tag, m[1].get('node_type'), str(m[1].get('exception_message'))[:1500], flush=True)
                    break
                if SRV[n].poll() is not None: print('SERVER DIED', n, open(f'comfy{n}.log').read()[-2000:], flush=True); boot(n); break
        except Exception as e:
            print('PROBLEM', tag, repr(e)[:300], flush=True)
            if SRV[n].poll() is not None:                       # server died (usually RAM): restart it and retry this take once
                print('SERVER DIED', n, open(f'comfy{n}.log').read()[-1500:], flush=True); boot(n)
                if not sc.get(f'retried{take}'): sc[f'retried{take}'] = 1; jobs.put((sc, take))
        lap(f'gpu{n} {tag} ' + ('ok' if ok else 'FAILED'), t); print(sh('free -g | sed -n 2p').stdout, flush=True)
if INFO:
    T = [threading.Thread(target=worker, args=(n,)) for n in (0, 1) if n == 0 or INFO1]; [x.start() for x in T]; [x.join() for x in T]
for x in SRV.values(): x.terminate()
print(open('comfy0.log').read()[-2500:])
json.dump(times, open('times.json', 'w'), indent=1); print(json.dumps(times, indent=1))
""")
for i, c in enumerate(cells): compile(c, f"cell{i}", "exec")
print("ok", len(CFG["shots"]), "shots x", CFG.get("takes", 1))
if "--push" in sys.argv:
    nb = {"nbformat": 4, "nbformat_minor": 5, "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"}},
          "cells": [{"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": c} for c in cells]}
    body = {"slug": f"{USER}/{PREFIX}-wan-{KEY}", "newTitle": f"{PREFIX}-wan-{KEY}", "text": json.dumps(nb), "language": "python", "kernelType": "notebook",
            "isPrivate": True, "enableGpu": True, "enableTpu": False, "enableInternet": True, "datasetDataSources": [], "competitionDataSources": [],
            "kernelDataSources": CFG.get("stills_from") or [f"{USER}/{PREFIX}-stills-{KEY}"], "modelDataSources": [], "categoryIds": [], "machineShape": "NvidiaTeslaT4"}
    tok = open(os.path.expanduser(os.path.join("~", ".kaggle", "access_token"))).read().strip()
    req = urllib.request.Request("https://www.kaggle.com/api/v1/kernels/push", data=json.dumps(body).encode(), headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"})
    print(urllib.request.urlopen(req, timeout=120).read().decode()[:400])
