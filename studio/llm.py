"""Our own text AI: an open model (Apache 2.0) run by llama.cpp's server on the runner's CPU. No account, no key, no usage limit.
Hosted services (Groq, Gemini, Claude, GPT) are left out on purpose: their free tiers have limits (owner's decision, 2026-12-22).
The server keeps what it has read: when two questions start with the same text (the sources), that text is read only once."""
import os, json, re, time, random, subprocess, tarfile, pathlib, urllib.request
from . import log

LLAMA = os.environ.get("LLAMA_BUILD", "b13604")          # pinned: a new build must not break an unattended run
REPO = os.environ.get("LLM_REPO") or "unsloth/Qwen3.6-35B-A3B-GGUF"          # best of 4 tested on 2026-12-22: strongest hooks, strictest fact check, fastest
FILE = os.environ.get("LLM_FILE") or "Qwen3.6-35B-A3B-UD-Q2_K_XL.gguf"
DIR = pathlib.Path(os.environ.get("LLM_DIR", pathlib.Path.home() / "llm"))
PORT = 8089
_srv = None

def _call(path, body=None, timeout=1800):
    q = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", data=json.dumps(body).encode() if body else None, headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(q, timeout=timeout).read())

def _start():
    global _srv
    if _srv and _srv.poll() is None: return
    t = time.time(); DIR.mkdir(parents=True, exist_ok=True); exe = next(DIR.rglob("llama-server"), None)
    if exe is None:
        tgz = DIR / "llama.tgz"
        urllib.request.urlretrieve(f"https://github.com/ggml-org/llama.cpp/releases/download/{LLAMA}/llama-{LLAMA}-bin-ubuntu-x64.tar.gz", tgz)
        with tarfile.open(tgz) as z: z.extractall(DIR / "bin", filter="data")
        tgz.unlink(); exe = next(DIR.rglob("llama-server"))
    from huggingface_hub import hf_hub_download
    model = hf_hub_download(REPO, FILE, local_dir=DIR / "model")
    out = open(DIR / "server.log", "w")      # --cache-ram: its default keeps 8 GB of old prompts; with a 12 GB model that filled the 15 GB runner, slowed it down and killed one (2026-12-22)
    _srv = subprocess.Popen([str(exe), "-m", model, "-c", "12288", "-np", "1", "--cache-ram", "1024", "-t", str(os.cpu_count()), "--jinja", "--host", "127.0.0.1", "--port", str(PORT)],
                            stdout=out, stderr=subprocess.STDOUT, env=dict(os.environ, LD_LIBRARY_PATH=str(exe.parent)))
    for _ in range(300):
        time.sleep(2)
        if _srv.poll() is not None: break
        try: _call("/health", timeout=5); log(f"writer ready: {FILE} ({time.time() - t:.0f}s)"); return
        except Exception: pass
    raise RuntimeError("the text AI did not start: " + (DIR / "server.log").read_text(errors="replace")[-800:])

def stop():
    """Frees the memory and disk the model needs before the video work starts."""
    global _srv
    if _srv: _srv.terminate(); _srv.wait(30); _srv = None
    for f in (DIR / "model").rglob("*.gguf") if not os.environ.get("KEEP_LLM") else (): f.unlink()

def ask(system, user, temp=0.7, max_tokens=2200, schema=None):
    for attempt in range(3):
        try:
            _start(); t = time.time()
            r = _call("/v1/chat/completions", {"messages": [{"role": "system", "content": system}, {"role": "user", "content": user}], "temperature": temp,
                      "max_tokens": max_tokens, "seed": random.randint(1, 2**31 - 1), "cache_prompt": True, "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "schema": schema}} if schema else {"type": "json_object"},
                      "repeat_penalty": 1.05,
                      "chat_template_kwargs": {"enable_thinking": False, "reasoning_effort": "low"}})
            m = r["choices"][0]["message"]; k = r.get("timings", {})
            log(f"writer {time.time() - t:.0f}s (read {k.get('prompt_n', '?')} new words at {k.get('prompt_per_second', 0):.0f}/s, wrote {k.get('predicted_n', '?')} at {k.get('predicted_per_second', 0):.0f}/s)")
            return re.sub(r"<think>.*?</think>", "", m.get("content") or "", flags=re.S).strip()
        except Exception as e:
            log(f"writer failed: {e!r}"[:600]); time.sleep(5)
    raise RuntimeError("no text AI available")

def ask_json(system, user, temp=0.7, tries=3, schema=None, max_tokens=2200):
    """Asks for JSON. The schema fixes its exact shape and length: without it the model once wrote on and on until its limit, three times (run #7).
    A failed answer is asked again a little warmer, because the same settings would give the same loop."""
    sys2 = system + "\nAnswer with ONE valid JSON object only. No markdown, no comments."
    for i in range(tries):
        m = re.search(r"\{.*\}", ask(sys2, user, temp + 0.3 * i, max_tokens, schema), flags=re.S)
        if m:
            try: return json.loads(m.group(0))
            except json.JSONDecodeError as e: log("writer gave broken JSON", str(e)[:80])
    raise ValueError("text AI gave no valid JSON")
