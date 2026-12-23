"""FLUX.2 klein: designs the cast and draws candidate key frames for a scene."""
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
lap('install', t)
""")
cells.append("""# ---- cast and key frames: FLUX.2 klein, same reference faces fed into every shot ----
t = time.time()
STILL = '''
import json, sys, torch, glob, os, time
from PIL import Image
t0 = time.time()
def say(*a): print(f'[still {time.time() - t0:.0f}s]', *a, flush=True)
from diffusers import Flux2KleinPipeline
import faulthandler; faulthandler.dump_traceback_later(150, repeat=True, file=sys.stdout)
cfg = json.load(open('/tmp/cfg.json'))
try:
    from huggingface_hub import snapshot_download
    src = snapshot_download('black-forest-labs/FLUX.2-klein-4B', cache_dir='/tmp/hf', allow_patterns=['model_index.json', 'scheduler/*', 'text_encoder/*', 'tokenizer/*', 'transformer/*', 'vae/*'], max_workers=8); say('downloaded')
except Exception as e:
    say('download failed, using the dataset', str(e)[:200]); src = os.path.dirname([p for p in glob.glob('/kaggle/input/**/model_index.json', recursive=True) if 'flux2-klein' in p][0])
pipe = Flux2KleinPipeline.from_pretrained(src, torch_dtype=torch.float16); say('loaded')
pipe.text_encoder.to('cuda:1'); jobs = {}
with torch.no_grad():
    for k, p in cfg['refs'].items(): jobs[k] = pipe.encode_prompt(prompt=p, device='cuda:1')[0].to('cuda:0')
    cfg['shots'] = [s for s in cfg['shots'] if s.get('still')]
    for s in cfg['shots']: jobs[s['name']] = pipe.encode_prompt(prompt=s['still'], device='cuda:1')[0].to('cuda:0')
pipe.text_encoder = None; import gc; gc.collect(); torch.cuda.empty_cache()
pipe.transformer.to('cuda:0'); pipe.vae.to('cuda:0'); say('prompts encoded')
def draw(key, size, refs, seed):
    kw = dict(prompt_embeds=jobs[key], width=size[0], height=size[1], num_inference_steps=4, guidance_scale=1.0, generator=torch.Generator('cpu').manual_seed(seed))
    if refs: kw['image'] = refs
    return pipe(**kw).images[0]
R = {}
for k, p in cfg['refs'].items():
    url = cfg.get('ref_images', {}).get(k)          # a supplied picture (e.g. the channel's brand owl) instead of a drawn one
    if url:
        import urllib.request, io
        im = Image.open(io.BytesIO(urllib.request.urlopen(url, timeout=120).read())).convert('RGBA')
        bg = Image.new('RGBA', im.size, (14, 59, 67, 255)); bg.alpha_composite(im); R[k] = bg.convert('RGB').resize((1024, 1024))
    else:
        R[k] = draw(k, (1024, 1024), None, 5)
    R[k].save(f'ref_{k}.png'); say('ref', k)
for s in cfg['shots']:
    for alt in range(4):
        im = draw(s['name'], tuple(s.get('size', (1280, 704))), [R[k] for k in ([] if s.get('after') else s['refs'])] + ([Image.open(f"still_{s['after']}_{alt}.png")] if s.get('after') else []) + ([Image.open(sorted(glob.glob('/kaggle/input/**/' + s['like'], recursive=True))[0]).convert('RGB')] if s.get('like') else []) or None, s['seed'] + 100 * alt); im.save(f"still_{s['name']}_{alt}.png"); say('still', s['name'], alt)
'''
json.dump(CFG, open('/tmp/cfg.json', 'w')); open('/tmp/still.py', 'w').write(STILL)
r = sp.Popen([sys.executable, '-u', '/tmp/still.py'], stdout=sp.PIPE, stderr=sp.STDOUT, text=True)
for line in r.stdout:
    if '[still' in line or 'Error' in line or 'File "' in line: print(line.rstrip()[:400], flush=True)
print('stills exit', r.wait())
lap('stills', t)
""")
for i, c in enumerate(cells): compile(c, f"cell{i}", "exec")
print("ok", sum(s["frames"] for s in CFG["shots"]) / 24, "seconds")
if "--push" in sys.argv:
    nb = {"nbformat": 4, "nbformat_minor": 5, "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"}},
          "cells": [{"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": c} for c in cells]}
    body = {"slug": f"{USER}/{PREFIX}-stills-{KEY}", "newTitle": f"{PREFIX}-stills-{KEY}", "text": json.dumps(nb), "language": "python", "kernelType": "notebook",
            "isPrivate": True, "enableGpu": True, "enableTpu": False, "enableInternet": True, "datasetDataSources": ["akshatgogari/yta-flux2-klein"] if USER == "akshatgogari" else [],
            "competitionDataSources": [], "kernelDataSources": CFG.get("stills_from") or [], "modelDataSources": [], "categoryIds": [], "machineShape": "NvidiaTeslaT4"}
    tok = open(os.path.expanduser(os.path.join("~", ".kaggle", "access_token"))).read().strip()
    req = urllib.request.Request("https://www.kaggle.com/api/v1/kernels/push", data=json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"})
    print(urllib.request.urlopen(req, timeout=120).read().decode()[:400])
