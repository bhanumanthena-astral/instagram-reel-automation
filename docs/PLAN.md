# JobReels: the plan

This replaces the architecture, reels, posting and OpenReply parts of `SPEC.md`. Its rules on facts, safety and practice mode still hold.

## How a day runs
| Time (India) | What happens | Where |
|---|---|---|
| about 4:40 am | Reads 20 companies' job feeds, keeps the suitable ones, picks 5 (2 Hyderabad, 2 rest of India, 1 abroad), saves an Excel file | GitHub Actions |
| When you ask | Makes the voice, designs each reel to fit it, checks the facts, sends them for approval | Claude, on this PC |
| When you're up | You tick or cross each reel | The app |
| 8:30, 12:30, 5:00, 7:30, 9:30 | Checks the job is still open, then posts | The app |
| All day | Someone comments LINK, they get the apply link by DM | The app |
| Every hour | Saves followers, views, saves, shares and link opens | The app |

The reel shows the location but never the apply link. The link is the reason to comment.

## Decisions
- **HyperFrames is gone.** `render/render.mjs` uses only Chrome and ffmpeg.
- **OpenReply isn't used.** It needs a web app, an always-on worker, Postgres and Redis. GitHub can't host that. The app does the same job: one DM per person per reel, paced, never sent twice.
- **The app posts, not Claude.** Your Instagram token stays in one place, and nothing can go out without your tick.
- **Comments are found two ways.** Meta says instant comment alerts need its Advanced Access. The app also checks for new comments every 5 minutes.
- **Videos are kept 14 days** in Cloudflare's free storage, which needs no card.

## Set it up
### 1. GitHub
1. Make an empty **private** repo called `jobreels`, then push this folder to it.
2. Actions > "Find today's jobs" > Run workflow.

### 2. Cloudflare
1. Workers & Pages > Create > Import a repository > `jobreels`. **Root directory: `app`**. Deploy command: `npx wrangler deploy`.
2. In the Worker's Settings > Variables and Secrets, add these as **secrets**:

| Name | Value |
|---|---|
| `APP_PASSWORD` | A long password you make up, at least 12 characters. Changing it later means connecting Instagram again |
| `INGEST_TOKEN` | A long random text you make up |
| `WEBHOOK_VERIFY_TOKEN` | Another random text |
| `IG_TOKEN` | From step 3 |
| `META_APP_SECRET` | From step 3 |

3. In GitHub: Settings > Secrets and variables > Actions. Add `APP_URL` (the app's `https://...workers.dev` address) and the same `INGEST_TOKEN`.

### 3. Instagram
1. Switch the Instagram account to Creator or Business. Keep it public.
2. At developers.facebook.com, create an app with the use case "Manage messaging & content on Instagram". New apps use **API setup with Unified login**, which needs a business portfolio.
3. Create a configuration with: `instagram_basic`, `instagram_content_publish`, `instagram_manage_comments`, `instagram_manage_messages`, `instagram_manage_insights`.
4. Generate access tokens > Add account > invite your Instagram account. Accept it in Instagram under Website permissions > Apps and websites > Tester invites. Then Generate token. That is `IG_TOKEN`.
5. App settings > Basic > App secret. That is `META_APP_SECRET`.
6. Configure webhooks: address `https://YOUR-APP/webhook`, your `WEBHOOK_VERIFY_TOKEN`, field `comments`. Privacy, terms and data deletion pages are at `/privacy`, `/terms` and `/data-deletion`.
7. In the app: Settings > Connect Instagram.

### 4. Making reels
Ask Claude in this project: `Make today's reels. Follow cloud/DAILY_PROMPT.md`. Voice is made only when you say so, because your key and spending record stay on this PC.

| Command | What it does |
|---|---|
| `python -m pipeline.make voice 1` | Makes the voice for job 1 (costs about ₹0.40) |
| `python -m pipeline.make preview 1` | Free look at the design, without voice |
| `python -m pipeline.make template 1` | Makes the reel with the ready-made design |
| `python -m pipeline.make upload 1` | Sends it to the app for your tick |
| `python -m pipeline.voice usage` | Shows this month's voice cost |

Limits: ₹100 a month and 5 new voiceovers a day, checked before every call. The spending record is `data/voice-usage.jsonl`. Don't delete it, or the limit starts again from zero.

### 5. Go live
1. Press **Practice now** on one reel. It should end as "Practice passed".
2. Settings > turn on **Post to Instagram for real**, then **Post now** on that reel.
3. Turn on **Send the job link by DM**. Comment LINK from a second account and check that one DM arrives.

## Getting to 1,000 followers
Nobody can promise this. It depends on whether a few reels take off. Aim for 1,000 in a month and judge each week by the numbers.

- **Week 1:** 5 a day, at least 2 different designs. Find which openings hold people.
- **Each Sunday:** in Results, sort by views, watch time, saves and shares. Make more of the top 2 kinds and stop the bottom 2.
- **By hand, 15 minutes a day:** reply to real comments, share each reel to your story, send it to college groups you belong to.
- **Profile:** say who it's for ("Fresher jobs, checked daily") and pin the 3 best reels.
- **If people comment but don't follow:** end more reels with "Follow for tomorrow's five".
- **Never:** bought followers, follow-for-follow, or DMs to people who didn't ask. These get pages restricted.

## Not proven yet
- Every real Instagram call.
- Whether Meta lets your new app publish and send DMs without review. Its docs allow it for accounts with a role on the app.
- How much of your Claude plan 5 designed reels a day uses.
