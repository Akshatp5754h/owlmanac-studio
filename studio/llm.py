"""Free text AI. Tries, in order: Groq free tier (GROQ_API_KEY), Gemini free tier (GEMINI_API_KEY),
then a local open model on CPU (Qwen3-8B GGUF via llama.cpp, Apache 2.0): always free, never rate-limited."""
import os, json, re, time, random, urllib.request
from . import log

LOCAL_REPO = os.environ.get("LOCAL_LLM_REPO", "Qwen/Qwen3-8B-GGUF")
LOCAL_FILE = os.environ.get("LOCAL_LLM_FILE", "Qwen3-8B-Q4_K_M.gguf")
_local = None

def _post(url, body, headers, timeout=180):
    q = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json", **headers})
    return json.loads(urllib.request.urlopen(q, timeout=timeout).read())

def _groq(system, user, temp):
    k = os.environ.get("GROQ_API_KEY")
    if not k: return None
    r = _post("https://api.groq.com/openai/v1/chat/completions",
              {"model": os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b"), "temperature": temp,
               "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}, {"Authorization": "Bearer " + k})
    return r["choices"][0]["message"]["content"]

def _gemini(system, user, temp):
    k = os.environ.get("GEMINI_API_KEY")
    if not k: return None
    m = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    r = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent", {
        "systemInstruction": {"parts": [{"text": system}]}, "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {"temperature": temp}}, {"x-goog-api-key": k})
    return r["candidates"][0]["content"]["parts"][0]["text"]

def _localllm(system, user, temp):
    global _local
    if _local is None:
        from huggingface_hub import hf_hub_download
        from llama_cpp import Llama
        p = hf_hub_download(LOCAL_REPO, LOCAL_FILE, cache_dir=os.environ.get("HF_HOME"))
        _local = Llama(model_path=p, n_ctx=16384, n_threads=os.cpu_count(), verbose=False)
    r = _local.create_chat_completion(messages=[{"role": "system", "content": system}, {"role": "user", "content": user + "\n/no_think"}],
                                      temperature=temp, max_tokens=4096, seed=random.randint(1, 2**31 - 1))  # fixed default seed repeated ideas
    return r["choices"][0]["message"]["content"]

def ask(system, user, temp=0.7):
    for name, fn in (("groq", _groq), ("gemini", _gemini), ("local", _localllm)):
        for attempt in range(2):
            try:
                t = time.time(); out = fn(system, user, temp)
                if out is None: break
                out = re.sub(r"<think>.*?</think>", "", out, flags=re.S).strip()
                log(f"llm {name} {time.time() - t:.0f}s"); return out
            except Exception as e:
                log(f"llm {name} failed: {e!r}"[:200]); time.sleep(10 * (attempt + 1))
    raise RuntimeError("no text AI available")

def ask_json(system, user, temp=0.7, tries=3):
    """Asks for JSON and repairs/retries until it parses."""
    sys2 = system + "\nAnswer with ONE valid JSON object only. No markdown, no comments."
    for i in range(tries):
        out = ask(sys2, user, temp)
        m = re.search(r"\{.*\}", out, flags=re.S)
        if m:
            try: return json.loads(m.group(0))
            except json.JSONDecodeError as e: user = user + f"\n\nYour last answer was not valid JSON ({e}). Return valid JSON only."
    raise ValueError("text AI gave no valid JSON")
