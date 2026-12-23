> **Read `PLAN.md` first.** It replaces the architecture, reels, posting and OpenReply sections below.

# JobReels: build spec

## What it does
1. **Find** early-career jobs in India from official company feeds, plus any connected webhook source.
2. **Write** a short script for each job with AI. Every fact is checked against the posting.
3. **Make** the reel: HyperFrames picture, Kokoro voice, sound effects.
4. **Queue** 5 a day across the week. I can preview, remove, reorder or change a time.
5. **Post** to Instagram, after checking again that the job is still open.
6. **Reply**: someone comments LINK, OpenReply sends them the official apply page.

Main action: one button, **Make this week's reels**. It makes 35 (5 x 7). A smaller **Make one now** does a single job. Both run only when I press them.

## What already exists
| Part | File | State |
|---|---|---|
| Job finder: Amazon, Workday, Greenhouse, Lever, SmartRecruiters | `pipeline/jobs.py`, `companies.json` | Logic has tests. The feeds were opened in a browser, but the finder has **not been run end to end on live data** |
| AI script writer and fact checker | `pipeline/writer.py` | Checker has tests. The live AI call is **not tested** |
| Voice, effects and mix | `pipeline/audio.py` | Working. It made the sample reels |
| Badge reel, 16 s, one job | `studio/badge/index.html` | Working, takes variables |
| Flip board reel, 14 s, up to 5 jobs | `studio/board/index.html` | Working, takes variables |
| Settings and SQLite | `pipeline/store.py` | Temporary. Replace with Postgres in phase 2, then delete |

`jobs.py` and `writer.py` use `store.py` for settings and history. Move them to the new database without changing their selection or checking rules, and keep the tests passing.

## Architecture
- **`web/`**: Next.js and TypeScript. Screens, API routes, single-user login.
- **`worker/`**: a Node process with BullMQ. Runs jobs one at a time and calls the Python pipeline and HyperFrames.
- **`pipeline/`**: Python 3.12, called by the worker. JSON in, JSON out.
- **`openreply/`**: my own clone of https://github.com/diwenne/openreply (MIT), a separate app with its own database.
- **Docker Compose**: one Postgres (two databases) and one Redis, shared.
- **Cloudflare Tunnel**: public HTTPS for OpenReply's webhook, the inbound job webhook and signed video links. Nothing else is exposed.

Rendering needs Chrome, Node and ffmpeg and takes about 2 minutes a reel, so the worker runs on my PC. It won't fit a free serverless host. Keep the web app, worker and storage separate so they can move to a server later.

Posting and DMs only work while the PC is on. After missed slots, move those reels to the next free slots. Never post a burst to catch up. For DMs all day, OpenReply's docs list a free setup (Vercel, Neon, Redis Cloud, Oracle VM). Offer that in phase 6.

## Setup (Windows)
Node 22.19 or newer, Python 3.12, Docker Desktop, ffmpeg (`winget install Gyan.FFmpeg`), Git, cloudflared, Chrome. ffmpeg and ffprobe must be on PATH. Use a `.venv` for Python. Download the Kokoro files `kokoro-v1.0.onnx` (about 325 MB) and `voices-v1.0.bin` into `voice/` from the `model-files-v1.0` release of https://github.com/thewh1teagle/kokoro-onnx

## Data
- **sources**: name, type (built_in, webhook), enabled, permission_confirmed_at, secret_hash
- **jobs**: source, external_id (unique with source), company, title, cities, apply_url, description, min_years, posted_on, deadline, status, last_checked_at
- **reels**: kind (badge, board), script, caption, theme, voice, video_path, cover_path, status, error
- **reel_jobs**: joins reels and jobs
- **slots**: reel, planned_at, posted_at, media_id, permalink
- **runs**: trigger, step, progress, counts, tokens_used, error
- **events**: a log I can read

Reel status: `draft, rendering, ready, posting, posted, needs_check, expired, removed, failed`.

## Sources
**Built-in (default):** `pipeline/jobs.py`.

**Internal scraper (off by default):** it belongs to my employer. The app must not turn it on until I confirm in Settings that I have the owner's written permission, and it saves the date. Take job fields only. Never import students, users or any personal data.

Inbound endpoint: `POST /api/inbound/jobs`, up to 200 jobs a call.
```json
{"jobs":[{"external_id":"abc-1","company":"Visa","title":"Data Engineer","locations":["Bengaluru"],
 "apply_url":"https://...","description":"...","posted_on":"2026-12-17","deadline":null}]}
```
- Sign the raw body with HMAC-SHA256 and a timestamp. Reject calls older than 5 minutes, bad signatures and repeats.
- Validate every field. `apply_url` must be https. Limit the body size and rate.
- Put a small mapper in front, so a different payload needs one file changed.
- If it has to be called instead, add a "Pull now" action. Fetch only from the host saved in Settings, and block private addresses and redirects to other hosts.
- These jobs go through the same early-career filter, fact check and still-open check.

## Scripts
Two modes: `claude -p` on my own plan, with tools switched off as `writer.py` does, or an API key. Send 12 jobs a call. Show tokens used per run. Never invent pay, batch year, deadline or skills. If the AI fails, use the plain template and say so.

Caption: company and role, two sentences, who can apply, skills, deadline if stated, "Comment LINK", then: "Found on the company's careers site on [date]. Not affiliated with [company]. Never pay anyone for a job." At most 5 hashtags.

## Reels
- Each day: 4 badge reels and 1 flip board.
- Render with `npx hyperframes render --quality delivery --variables-file x.json --strict-variables -o out.mp4`, version pinned in `studio/package.json`. Set `HYPERFRAMES_NO_TELEMETRY=1` and `DO_NOT_TRACK=1`.
- Then `audio.mix()` adds the voice and effects. Badge voice slots, in seconds (start, room): (0.12, 2.4), (2.95, 3.05), (6.15, 2.3), (8.62, 3.4), (12.4, 3.4). Board: (0.12, 2.3), (2.7, 3.0), (6.6, 2.7), (9.85, 3.9).
- `mix()` reports lines that don't fit. Shorten and retry. Never let two lines overlap.
- The flip board says "GET ALL n", so pass the real number of jobs. Never repeat a job to fill it.
- Five colour sets (ground, strap, ink, pop). Never the same one twice in a row:
  `#F0A51E #1D1A15 #1D1A15 #D8431F` | `#2B47D1 #F2B632 #F8F4EA #D8431F` | `#C9432A #1D1A15 #F8F4EA #1F6B5A` | `#0F5647 #EE7A3B #F8F4EA #2B47D1` | `#E9A3B4 #2B47D1 #1D1A15 #1F6B5A`
- Keep text between y 288 and 1248 and x 65 and 888, so Instagram and Shorts buttons don't cover it.
- Company names as plain text only. No company logos.
- Save a cover from the opening badge.
- Don't put the React Bits lanyard in the videos. It moves with live physics, and HyperFrames needs every frame to be repeatable. The videos have their own badge.

## Queue and posting
- Default slots (IST): 08:30, 12:30, 17:00, 19:30, 21:30. Editable.
- Jobs with a near deadline go first. Skip a job that closes on or before its slot. Never put the same company back to back.
- Check the job is still open just before posting. If it closed, mark it expired and move the next reel up. If the site can't be reached, hold and retry. Don't assume.
- **Instagram API with Instagram Login**, for my own professional account added as a tester on my own Meta app. OpenReply's docs say its permissions work this way without App Review. Publishing also needs `instagram_business_content_publish`: confirm it works in phase 5 before building further on it.
- With this login Instagram needs a **public `video_url`**. Uploading a local file works only with Facebook Login for Business. Serve the file through the tunnel at a random signed link that expires in 30 minutes and works for that one file.
- Create a container (`media_type=REELS`), check its status once a minute for up to 5 minutes, then publish. Meta's page gives the daily limit as both 100 and 50, so stay under 50.
- If the connection drops during publish, set `needs_check` and ask me. Never retry on its own, because that could post twice.
- A **practice mode** switch, on by default, does everything except the final publish.

## OpenReply (comment to DM)
- Follow its `docs/setup.md`, "Your own Meta app" path. Zernio is the paid alternative.
- Its API and MCP are **read-only**, so campaigns can't be created from outside. Add one small endpoint to my clone: `POST /api/v1/campaigns`, with a new `campaigns:write` key scope, reusing its own create-campaign validation and link code. Add tests in its style. Keep it on a branch so upstream updates merge easily.
- After a reel is posted, create a campaign for its media ID: keyword LINK, whole word, a tracked link to the official apply page, button "Apply page".
- A DM has at most two link buttons. For flip boards, link to a small public page listing that reel's open jobs.
- Follow gate: off at first, with a switch in Settings.
- When a job closes, change the DM to say so.
- Show sent, failed and click counts in JobReels through the read API.

## Security
Single-user login. All secrets in `.env` or encrypted in the database, never sent to the browser or logged. App ports listen on localhost only. The tunnel exposes only the routes listed above.

## Phases
| # | Build | Done when |
|---|---|---|
| 1 | Run the job finder on live feeds, fix what breaks, then script, render and mix one reel | I watch one new reel made from a job that is open today |
| 2 | Docker, database, worker, run history, retries | "Make one" works from the command line, and restarting mid-run neither loses nor repeats work |
| 3 | Web app: Home, Queue, Reel, Sources, Settings, with the lanyard | I press the button and watch real progress through to a finished reel |
| 4 | Inbound webhook connector | Signed test call works. Bad signature, repeat and oversized calls are rejected |
| 5 | Instagram posting | Practice mode passes, then one real post after my click |
| 6 | OpenReply and the campaign endpoint | A comment from a second account gets the right link once |
| 7 | Full week | 35 reels made, 3 days run without help, failures shown clearly |

Later: YouTube Shorts, affiliate links, paid job posts. Label anything paid as paid.
