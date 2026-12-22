# Owlmanac Studio: automatic AI film channels (free)

Runs on its own: no laptop, no monitoring, no cost. Three times a day GitHub (free) wakes it up. For every channel in `channels/`, it:

1. **Learns**: reads each past video's views and watch % (YouTube Analytics) and what is trending in the niche (YouTube search).
2. **Picks an idea**: the AI proposes ideas; the **niche guard** throws away anything outside the channel's niche.
3. **Researches** (fact channels): Wikipedia and Wikisource. No sources, no video.
4. **Writes** the film as a shot list, then **fact-checks** it against the sources. Fails, no video.
5. **Films on Kaggle GPU**: FLUX.2 klein stills -> best still picked automatically -> LTX-2.5 for speaking and quiet shots (with sound), Wan 2.2 for action, 3 takes each.
6. **Picks takes on CPU**: same face throughout (face check), spoken line clearly heard (Whisper). A shot with no good take drops the whole video (quality gate).
7. **Finishes on CPU**: 16->24 fps for action shots, Real-ESRGAN upscale to 1080p, edit, word-by-word captions, thumbnail.
8. **Uploads** public, with YouTube's "altered or synthetic content" disclosure switched on, and the sources in the description.
9. Saves what it made in `state/` so the next run learns from it.

GPU is used only for stills and filming. Everything else runs on free CPU.

## One-time setup (about 20 minutes, everything free)

### 1. GitHub
1. Create a free account at github.com.
2. Create a **public** repository (public repositories get unlimited free Actions minutes; private ones get 2,000 a month, which is not enough). The code is visible; your keys are not (they are stored as encrypted secrets).
3. Upload everything in this `studio` folder to it (or let Claude push it for you).

### 2. Kaggle key
On kaggle.com > Settings > API, create a token. In the GitHub repository: Settings > Secrets and variables > Actions > New repository secret:
- `KAGGLE_TOKEN`: the token text
- `KAGGLE_USER`: your Kaggle username

### 3. YouTube (once per channel)
1. At console.cloud.google.com create a project (free). Enable **YouTube Data API v3** and **YouTube Analytics API**.
2. OAuth consent screen: type External, add your email, then press **Publish app** (otherwise Google expires the permission after 7 days).
3. Credentials > Create OAuth client ID > Desktop app. Download the JSON as `client_secret.json`.
4. On your PC: `pip install google-auth-oauthlib` then `python tools/yt_auth.py client_secret.json`. Sign in with the channel's account and click Allow.
5. Save the printed line as a GitHub secret named as in the channel file, e.g. `YT_TOKEN_OWLMANAC`.
6. **Important:** YouTube keeps videos uploaded through a new, unaudited API project **private** until the project passes YouTube's free API compliance audit. Apply once with the "YouTube API Services - Audit and Quota Extension" form (search that name). Until it is approved, videos upload as private and you can switch them to public by hand.
7. Optional: a free API key (Credentials > API key) saved as `YOUTUBE_API_KEY` lets the idea step see what is trending.

### 4. Optional faster writing (free tiers)
Without these the AI writer runs on the GitHub machine's CPU (free, slower). With them it is faster:
- `GROQ_API_KEY` from console.groq.com (free tier)
- `GEMINI_API_KEY` from aistudio.google.com (free tier; Google may use free-tier prompts to improve its products)

### 5. Start
Actions tab > studio > Run workflow (tick "dry" first to see ideas and scripts without using GPU). After that it runs by itself.

## Add a channel
Copy `channels/owlmanac.json`, change `name`, `niche`, `must`, `never`, `research` ("facts" for factual niches, "story" for original fiction), `sources`, `prefix` (short, unique), `youtube_secret`, and set `enabled` to true. Use `YT_TOKEN_CHANNEL2` or `YT_TOKEN_CHANNEL3` as its `youtube_secret` (a 4th channel needs one more line in .github/workflows/studio.yml). Do step 3 for its YouTube account.

## Budget
One 10 s film is about 1.2-1.5 Kaggle GPU hours (stills, then LTX and Wan in parallel on the two GPU slots). Set `videos_per_run` per channel so the total stays inside your weekly Kaggle hours.
