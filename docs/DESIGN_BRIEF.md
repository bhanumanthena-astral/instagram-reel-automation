# Web app design brief

**Who it's for:** one person running a job page after work. Often a quick weekend session, on a laptop, sometimes checking from a phone.
**What it must do:** show what's going out today, make it easy to start a batch, and make problems obvious.
**Feel:** a small print shop for ID badges. Physical, quick and a bit playful. Not a generic dashboard.

## Look
Take it from the reels so the app and videos are one family.
- Type: Mona Sans, using its width range for contrast. The file is in `studio/badge/assets/fonts/`.
- Colour: warm paper `#F8F4EA`, near-black `#1D1A15`, and strong studio colours: `#F0A51E`, `#2B47D1`, `#C9432A`, `#0F5647`. One leads each screen. Status always has words too, never colour alone.
- Avoid: purple gradients, glass panels, rows of identical stat cards, icons in rounded squares, tiny uppercase labels, emojis.

## The lanyard
Add it with `npx shadcn@latest add @react-bits/Lanyard-TS-TW`. It needs `three`. Useful props: `frontImage`, `backImage`, `strapColor`, `cardColor`, `finish`, `orientation`, `intro`, `interactive`.

It has a job on **Home**: it shows the next reel to go out.
- Front: company, "Your name here", role. Back: posting time, city and apply-by date. Draw both as images from real data.
- Drag to swing, click to flip. The same details are also normal text beside it, with normal buttons.
- When a batch starts, a fresh badge drops in as each reel finishes. The strap takes that reel's colour.
- Use it once, on Home. Load it lazily. On phones, with reduced motion or without WebGL, show a still badge.
- License: free inside a product. Don't resell or republish the component itself.

## Screens
1. **Home**: lanyard, today's 5 slots, the "Make this week's reels" button, live progress in plain words ("Making reel 12 of 35: Visa, Data Engineer"), and anything that needs me.
2. **Queue**: the week as 7 columns of covers. Drag to reorder, plus a keyboard way to do the same. Works as a list on a phone.
3. **Reel**: video, script, caption, source job link. Edit text and remake, post now, remove.
4. **Sources**: each company with jobs found and last error. Internal webhook with its permission switch.
5. **Settings**: Instagram, OpenReply, AI mode, voice, times, practice mode.
6. **Results**: comments, DMs sent, link clicks per reel.

## Motion
- Movement explains what changed: a reel moves from making to queue, a slot fills, a badge drops in.
- 150 to 300 ms for controls. Only the lanyard may be slower. Nothing loops while idle.
- Respect reduced motion everywhere.

## Must hold
Contrast 4.5:1 for text, full keyboard use, 44 px touch targets, no sideways scroll at 375 px. Every screen has real empty, loading and error states. Buttons say what happens: "Post now", not "Submit".
