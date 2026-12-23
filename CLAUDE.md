# JobReels
Turns early-career jobs in India into Instagram reels, posts them, and DMs the apply link.
Read `docs/PLAN.md` first: it replaces parts of `docs/SPEC.md`. Read `docs/DESIGN_BRIEF.md` before any screen.
The daily reel run follows `cloud/DAILY_PROMPT.md`.

- Windows PC. Give PowerShell commands.
- Tests: `python -m pytest -q`, and `npm test` in `app/`. Keep them passing.
- Don't use HyperFrames. The badge, flip board and `samples/` videos are not the quality bar.
- Show the location in the reel and caption. Never show the apply link there: it goes out by DM only.
- Never invent job facts. Never use company logos.
- Practice mode is on by default. Never post or DM for real without my click.
- The internal scraper source stays off until I confirm written permission.
- Don't put any AI tool's name in captions, videos, app text or commit messages.
- Never commit `.env`, tokens, `voice/`, `data/` or rendered videos other than `samples/`.
- Voice: Sarvam `bulbul:v3`, speaker `ishita`, always. Make it only when I ask, never in tests or on a schedule. Never print the key in `.env`. Stop at the ₹100 monthly limit.
- The page is "Jobs with Meera". Meera is a cartoon mascot, never presented as a real recruiter.
