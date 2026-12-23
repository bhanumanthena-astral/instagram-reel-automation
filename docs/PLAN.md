# JobReels: the plan

This replaces the architecture, reels, posting and OpenReply parts of `SPEC.md`. Its rules on facts, safety and practice mode still hold.

## How a day runs
| Time (India) | What happens | Where |
|---|---|---|
| about 4:40 am | Reads 20 companies' job feeds, keeps the suitable ones, picks 5 (2 Hyderabad, 2 rest of India, 1 abroad), saves an Excel file | GitHub Actions |
| 5:30 am | Designs and renders 5 reels, checks the facts, sends them for approval | Claude cloud task |
| Any time | "Make reels without the cloud designer" makes the ready-made reels, by hand or when scripts are added to `jobs/scripts/` | GitHub Actions |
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
3. Actions > "Make reels without the cloud designer" > Run workflow. This proves the voice and rendering work. Download the reel from the run's page.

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

### 4. Claude cloud
1. At claude.ai/code, connect GitHub and allow the `jobreels` repo.
2. New environment. Setup script: paste `cloud/setup.sh`. Variables: `APP_URL`, `INGEST_TOKEN`, `JOBREELS_VOICE=/opt/jobreels-voice`. Network: Full, or Limited with package managers plus your app's address and the careers sites.
3. New scheduled task on that repo and environment, daily at 5:30 am India time, model Opus 5.6. Prompt: `Follow cloud/DAILY_PROMPT.md`.
4. Put your own skills in `.claude/skills/` and your references in `references/`.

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
- The voice, the cloud run, Cloudflare hosting, and every real Instagram call.
- Whether Meta lets your new app publish and send DMs without review. Its docs allow it for accounts with a role on the app.
- How much of your Claude plan 5 designed reels a day uses. If it's too much, use the GitHub backup for some.
