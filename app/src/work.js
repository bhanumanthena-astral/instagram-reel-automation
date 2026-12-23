import { all, hmac, log, nextSlot, one, run, settings, wants, istDay } from "./lib.js";
import { client, renew, sync } from "./instagram.js";
const MIN = 60e3, HOUR = 60 * MIN, DAY = 24 * HOUR;

/** true, false, or null when the careers site can't be reached. Nothing is thrown away over a bad connection. */
export async function stillOpen(r) {
  if (r.deadline && r.deadline <= istDay()) return false;
  if (!r.check_url?.startsWith("https://")) return null;
  try {
    const x = await fetch(r.check_url, { headers: { "user-agent": "JobReels/1.0 (personal job page; reads public job feeds)" }, signal: AbortSignal.timeout(15e3) });
    if (x.status === 404 || x.status === 410) return false;
    if (x.status !== 200) return null;
    const kind = r.job_id.split(":")[0];
    if (kind === "wd") { const i = (await x.json()).jobPostingInfo || {}; return i.posted !== false && i.canApply !== false; }
    if (kind === "sr") return (await x.json()).active !== false;
    if (kind === "az") return x.url.includes(r.job_id.slice(3)) && !/no longer (available|open|accepting)/i.test(await x.text());
    return true;
  } catch { return null; }
}

export async function videoLink(env, id, base, minutes = 60) { const e = Date.now() + minutes * MIN; return `${base}/v/${id}?e=${e}&s=${await hmac(env.APP_PASSWORD, `video:${id}:${e}`)}`; }
export async function freeSlot(db, cfg) { return nextSlot(cfg.slots, (await all(db, "SELECT slot FROM reels WHERE status IN ('approved','uploading','publishing') AND slot IS NOT NULL")).map(r => r.slot)); }

const set = (db, id, from, to, note = "", extra = "", ...a) => run(db, `UPDATE reels SET status=?,note=?,changed_at=?${extra} WHERE id=? AND status=?`, to, note, Date.now(), ...a, id, from);
const hold = (db, id, note) => run(db, "UPDATE reels SET note=? WHERE id=?", note, id);

export async function publish(env, ig, cfg) {
  const db = env.DB;
  // If the connection dropped while publishing, it may or may not be live. A person has to look.
  await run(db, "UPDATE reels SET status='needs_check',note='The connection dropped while posting. Look on Instagram, then choose what happened.' WHERE status='publishing' AND changed_at<?", Date.now() - 10 * MIN);

  for (const r of await all(db, "SELECT * FROM reels WHERE status='uploading' LIMIT 2")) {
    let s; try { s = await ig.call(r.container_id, { query: { fields: "status_code,status" } }); } catch (e) { await hold(db, r.id, e.message); continue; }
    if (s.status_code === "IN_PROGRESS") { if (Date.now() - r.changed_at > 30 * MIN) await set(db, r.id, "uploading", "failed", "Instagram took too long to process the video."); continue; }
    if (s.status_code !== "FINISHED") { await set(db, r.id, "uploading", "failed", `Instagram couldn't use the video: ${s.status || s.status_code}`); continue; }
    if (cfg.practice) { await set(db, r.id, "uploading", "practised", "Practice run passed. Instagram accepted the video, and nothing was posted."); continue; }
    if (!await set(db, r.id, "uploading", "publishing")) continue;
    let m; try { m = await ig.call(`${ig.id}/media_publish`, { method: "POST", body: { creation_id: r.container_id } }); }
    catch (e) { await set(db, r.id, "publishing", e.unsure ? "needs_check" : "failed", e.unsure ? "The connection dropped while posting. Look on Instagram, then choose what happened." : e.message); continue; }
    await set(db, r.id, "publishing", "posted", "", ",media_id=?,posted_at=?", m.id, Date.now()); await log(db, `Posted ${r.company}: ${r.role}`);
    try { await run(db, "UPDATE reels SET permalink=? WHERE id=?", (await ig.call(m.id, { query: { fields: "permalink" } })).permalink, r.id); } catch { }
  }

  // One reel at a time, so missed posts never go out in a burst.
  if (await one(db, "SELECT 1 FROM reels WHERE status IN ('uploading','publishing')")) return;
  const r = await one(db, "SELECT * FROM reels WHERE status='approved' AND slot<=? ORDER BY slot LIMIT 1", Date.now()); if (!r) return;
  if (Date.now() - r.slot > 45 * MIN) { await run(db, "UPDATE reels SET slot=?,note='Missed its time, so it moved to the next free one.' WHERE id=?", await freeSlot(db, cfg), r.id); return; }
  if (!cfg.base_url) return hold(db, r.id, "Open the app once so it knows its own address.");
  const open = await stillOpen(r);
  if (open === false) { await set(db, r.id, "approved", "expired", "The job closed before this went out."); await env.MEDIA.delete(`video:${r.id}`); return; }
  if (open === null) return hold(db, r.id, "The careers site can't be reached. Trying again in 5 minutes.");
  try {
    const c = await ig.call(`${ig.id}/media`, { method: "POST", body: { media_type: "REELS", video_url: await videoLink(env, r.id, cfg.base_url), caption: r.caption, share_to_feed: true } });
    await set(db, r.id, "approved", "uploading", "", ",container_id=?", c.id);
  } catch (e) { e.unsure ? await hold(db, r.id, "Instagram didn't answer. Trying again in 5 minutes.") : await set(db, r.id, "approved", "failed", e.message); }
}

const flat = t => String(t || "").replace(/\s+/g, " ").trim(), start = t => flat(t).slice(0, 200);
/** The same caption, or a rewritten one that names the company and the exact role of only one waiting reel. -1 if unsure. */
function match(mine, text, day) {
  const l = mine.map((r, i) => ({ r, i })).filter(x => day >= x.r.day), same = l.find(x => start(x.r.caption).length > 30 && start(x.r.caption) === start(text)); if (same) return same.i;
  const has = w => w && new RegExp(`(?<![\\p{L}\\p{N}])${flat(w).replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}(?![\\p{L}\\p{N}])`, "iu").test(flat(text)), named = l.filter(x => has(x.r.company) && has(x.r.role));
  return named.length === 1 ? named[0].i : -1;
}
/** Finds reels posted by hand, so comments on them get answered too. Returns how many it linked. */
export async function adopt(env, ig) {
  const db = env.DB, mine = await all(db, "SELECT id,day,company,role,caption FROM reels WHERE status IN ('review','approved','practised','rejected','failed','expired') AND day>=? ORDER BY day DESC,n", istDay(Date.now() - 7 * DAY)); if (!mine.length) return 0;
  let n = 0;
  for (const m of (await ig.call(`${ig.id}/media`, { query: { fields: "id,caption,permalink,timestamp", limit: "25" } })).data || []) {
    const at = Date.parse(m.timestamp) || Date.now(), i = match(mine, m.caption, istDay(at));
    if (i < 0 || await one(db, "SELECT 1 FROM reels WHERE media_id=?", String(m.id))) continue;
    const [r] = mine.splice(i, 1);
    if (await run(db, "UPDATE reels SET status='posted',note='Posted by hand.',slot=NULL,media_id=?,permalink=?,posted_at=?,changed_at=? WHERE id=? AND status IN ('review','approved','practised','rejected','failed','expired')", String(m.id), m.permalink || "", at, Date.now(), r.id)) { n++; await log(db, `Found your post for ${r.company}: ${r.role}`); }
  }
  return n;
}

/** Saves a comment that asks for the link. The same person gets one DM per reel, however often they comment. */
export async function noteComment(db, cfg, me, { id, text, media, user, username, at }) {
  if (!id || !media || !wants(text, cfg.keyword) || user === me?.id || (username && username === me?.username)) return 0;
  const r = await one(db, "SELECT id FROM reels WHERE media_id=?", String(media)); if (!r) return 0;
  return run(db, "INSERT OR IGNORE INTO dms(comment_id,reel_id,user_id,username,at) VALUES(?,?,?,?,?)", String(id), r.id, String(user || username || id), username || "", at || Date.now());
}

/** Reads recent comments directly. Meta only pushes comments to fully approved apps, so this is the safety net. */
export async function poll(env, ig, cfg) {
  for (const r of await all(env.DB, "SELECT id,media_id FROM reels WHERE status='posted' AND posted_at>? ORDER BY polled_at LIMIT 6", Date.now() - 7 * DAY)) {
    await run(env.DB, "UPDATE reels SET polled_at=? WHERE id=?", Date.now(), r.id);
    try { for (const c of (await ig.call(`${r.media_id}/comments`, { query: { fields: "id,text,username,from,timestamp", limit: "50" } })).data || []) await noteComment(env.DB, cfg, ig, { id: c.id, text: c.text, media: r.media_id, user: c.from?.id, username: c.username || c.from?.username, at: Date.parse(c.timestamp) || undefined }); }
    catch (e) { await log(env.DB, `Couldn't read comments on ${r.id}: ${e.message}`); }
  }
}

export function message(r, base) {
  if (r.closed) return `Hi! ${r.company} has closed the ${r.role} opening, sorry. We post new jobs every day.`;
  return [`Hi! Here's the ${r.role} job at ${r.company}.`, `Location: ${r.location}`, `Who can apply: ${r.who}`, r.deadline ? `Apply by: ${r.deadline}` : "", `Official apply page: ${base}/go/${r.id}`,
    r.region === "international" ? "This one is outside India, so check the visa rules on the page." : "", "Never pay anyone for a job."].filter(Boolean).join("\n").slice(0, 950);
}

export async function sendDms(env, ig, cfg, most = 5) {
  if (!cfg.dms || !cfg.base_url || Date.now() < (cfg.dm_pause || 0)) return;
  const db = env.DB;
  await run(db, "UPDATE dms SET status='failed',note='Too old. Instagram only allows a reply within 7 days.' WHERE status='waiting' AND at<?", Date.now() - 6.9 * DAY);
  const { n } = await one(db, "SELECT COUNT(*) n FROM dms WHERE sent_at>?", Date.now() - HOUR);
  for (const d of await all(db, "SELECT * FROM dms WHERE status='waiting' ORDER BY at LIMIT ?", Math.max(0, Math.min(most, cfg.dm_per_hour - n)))) {
    if (!await run(db, "UPDATE dms SET status='sending',tries=tries+1,sent_at=? WHERE comment_id=? AND status='waiting'", Date.now(), d.comment_id)) continue;
    const r = await one(db, "SELECT * FROM reels WHERE id=?", d.reel_id);
    try { await ig.call(`${ig.id}/messages`, { method: "POST", body: { recipient: { comment_id: d.comment_id }, message: { text: message(r, cfg.base_url) } } }); await run(db, "UPDATE dms SET status='sent',note='' WHERE comment_id=?", d.comment_id); }
    catch (e) {
      // Unsure means it may have arrived, so it isn't sent twice. Limits pause everything for half an hour.
      const limited = [4, 17, 32, 613].includes(e.code);
      await run(db, "UPDATE dms SET status=?,note=? WHERE comment_id=?", limited && d.tries < 3 ? "waiting" : e.unsure ? "unsure" : "failed", e.message, d.comment_id);
      if (limited) { await run(db, "INSERT INTO settings VALUES('dm_pause',?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", String(Date.now() + 30 * MIN)); return log(db, "Instagram asked us to slow down, so DMs are paused for 30 minutes."); }
    }
  }
}

async function recheck(db) {
  const r = await one(db, "SELECT * FROM reels WHERE status='posted' AND closed=0 AND posted_at>? AND checked_at<? ORDER BY checked_at LIMIT 1", Date.now() - 14 * DAY, Date.now() - 12 * HOUR); if (!r) return;
  await run(db, "UPDATE reels SET checked_at=?,closed=? WHERE id=?", Date.now(), await stillOpen(r) === false ? 1 : 0, r.id);
}

export async function tick(env, minute = new Date().getUTCMinutes()) {
  const cfg = await settings(env.DB), ig = await client(env);
  if (!ig) { await run(env.DB, "UPDATE reels SET note='Connect Instagram in Settings first.' WHERE status='approved' AND slot<=?", Date.now()); return; }
  for (const [name, f] of [["Finding your posts", () => adopt(env, ig)], ["Posting", () => publish(env, ig, cfg)], ["Comments", () => poll(env, ig, cfg)], ["DMs", () => sendDms(env, ig, cfg)], ["Job check", () => recheck(env.DB)],
    ...(minute < 5 ? [["Numbers", () => sync(env, ig)], ["Token", () => renew(env, ig)]] : [])]) try { await f(); } catch (e) { await log(env.DB, `${name} failed: ${e.message}`); }
}
