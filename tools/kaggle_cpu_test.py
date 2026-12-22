"""Runs a studio test on a free Kaggle CPU notebook (no GPU quota): bundles the code into the notebook.
python tools/kaggle_cpu_test.py tests/test_write.py [args...]   -> notebook <prefix>-studio-test"""
import sys, os, json, pathlib, urllib.request
ROOT = pathlib.Path(__file__).resolve().parent.parent
USER = os.environ.get("KAGGLE_USER", "akshatgogari")
files = {str(p.relative_to(ROOT)).replace("\\", "/"): p.read_text(encoding="utf-8") for p in
         list((ROOT / "studio").glob("*.py")) + list((ROOT / "channels").glob("*.json")) + list((ROOT / "tests").glob("*.py")) + list((ROOT / "actors").glob("*.py"))}
cmd = " ".join(sys.argv[1:])
cell = f"""import os, json, subprocess, sys, pathlib
FILES = {json.dumps(files)}
R = pathlib.Path('/kaggle/working/studio')
for k, v in FILES.items(): p = R / k; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(v)
print(subprocess.run('lscpu | grep -i -E "model name|flags" | cut -c1-200; pip install -q faster-whisper spandrel opencv-python-headless imageio-ffmpeg huggingface_hub', shell=True, capture_output=True, text=True).stdout)
r = subprocess.run('pip install -q llama-cpp-python --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu', shell=True, capture_output=True, text=True); print('llama', r.returncode, r.stderr[-500:])
os.environ['STUDIO_WORK'] = '/kaggle/working/work'
p = subprocess.Popen([sys.executable, '-u'] + {cmd.split()!r}, cwd=R, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
for line in p.stdout: print(line.rstrip()[:3000], flush=True)
print('exit', p.wait())
"""
nb = {"nbformat": 4, "nbformat_minor": 5, "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"}},
      "cells": [{"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [], "source": cell}]}
slug = os.environ.get("TEST_SLUG", "owlmanac-studio-test")
body = {"slug": f"{USER}/{slug}", "newTitle": slug, "text": json.dumps(nb), "language": "python", "kernelType": "notebook", "isPrivate": True,
        "enableGpu": False, "enableTpu": False, "enableInternet": True, "datasetDataSources": [], "competitionDataSources": [], "kernelDataSources": [],
        "modelDataSources": [], "categoryIds": []}
tok = open(os.path.expanduser(os.path.join("~", ".kaggle", "access_token"))).read().strip()
req = urllib.request.Request("https://www.kaggle.com/api/v1/kernels/push", data=json.dumps(body).encode(), headers={"Authorization": "Bearer " + tok, "Content-Type": "application/json"})
print(urllib.request.urlopen(req, timeout=120).read().decode()[:300])
