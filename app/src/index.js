import { DEFAULTS, all, fail, hmac, init, json, log, one, put, run, same, settings } from "./lib.js";
import { client, connect, sync } from "./instagram.js";
import { adopt, freeSlot, noteComment, poll, publish, sendDms, tick } from "./work.js";

const ID = /^\d{4}-\d\d-\d\d-[1-9]$/, WEEKS2 = 14 * 86400, MAX = 24.5 * 1048576;
const SAFE = { "x-content-type-options": "nosniff", "referrer-policy": "no-referrer", "x-frame-options": "DENY", "content-security-policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'" };

async function signedIn(req, env) {
  const [e, s] = (/(?:^|;\s*)jr=([^;]+)/.exec(req.headers.get("cookie") || "")?.[1] || "").split(".");
  return Number(e) > Date.now() && same(s, await hmac(env.APP_PASSWORD, `session:${e}`));
}
async function login(req, env, url) {
  const since = Date.now() - 15 * 60e3; await run(env.DB, "DELETE FROM logins WHERE at<?", since);
  if ((await one(env.DB, "SELECT COUNT(*) n FROM logins")).n >= 8) return fail(429, "Too many wrong passwords. Wait 15 minutes.");
  const { password } = await req.json().catch(() => ({}));
  if (!same(await hmac("compare", String(password || "")), await hmac("compare", env.APP_PASSWORD))) { await run(env.DB, "INSERT INTO logins VALUES(?)", Date.now()); return fail(401, "That password isn't right."); }
  await put(env.DB, "base_url", url.origin);
  const e = Date.now() + 30 * 864e5;
  return json({ ok: true }, 200, { "set-cookie": `jr=${e}.${await hmac(env.APP_PASSWORD, `session:${e}`)}; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=2592000` });
}

/** Video players ask for pieces of a file, so pieces are what they get. */
async function video(req, env, id) {
  const b = ID.test(id) && await env.MEDIA.get(`video:${id}`, "arrayBuffer"); if (!b) return new Response("Not found", { status: 404 });
  const h = { "content-type": "video/mp4", "accept-ranges": "bytes", "cache-control": "private, max-age=600", ...SAFE }, m = /^bytes=(\d*)-(\d*)$/.exec(req.headers.get("range") || "");
  if (!m || (!m[1] && !m[2])) return new Response(req.method === "HEAD" ? null : b, { headers: { ...h, "content-length": String(b.byteLength) } });
  const from = m[1] ? +m[1] : Math.max(0, b.byteLength - +m[2]), to = Math.min(b.byteLength - 1, m[1] && m[2] ? +m[2] : b.byteLength - 1);
  if (from > to) return new Response(null, { status: 416, headers: { "content-range": `bytes */${b.byteLength}` } });
  return new Response(new Uint8Array(b, from, to - from + 1), { status: 206, headers: { ...h, "content-length": String(to - from + 1), "content-range": `bytes ${from}-${to}/${b.byteLength}` } });
}

async function ingest(req, env, url, [kind, id]) {
  if (!env.INGEST_TOKEN || !same(await hmac("compare", (req.headers.get("authorization") || "").replace(/^Bearer /, "")), await hmac("compare", env.INGEST_TOKEN))) return fail(401, "Wrong upload token.");
  if (kind === "usage" && req.method === "POST") {
    const d = await req.json().catch(() => ({})), ok = v => Number.isFinite(v) && v >= 0 && v < 1e7;
    if (!/^\d{4}-\d{2}$/.test(d.month || "") || ![d.characters, d.rupees, d.limit].every(ok)) return fail(400, "Those aren't voice totals.");
    await put(env.DB, "voice_usage", { month: d.month, characters: d.characters, rupees: d.rupees, limit: d.limit, at: Date.now() }); return json({ ok: true });
  }
  if (kind === "reel" && req.method === "POST") {
    const text = await req.text(); if (text.length > 20000) return fail(413, "Too much text.");
    let d; try { d = JSON.parse(text); } catch { return fail(400, "That isn't JSON."); }
    const need = ["id", "company", "title", "role", "who", "location", "url", "check", "hook", "caption", "job_id"], bad = need.find(k => typeof d[k] !== "string" || !d[k] || d[k].length > 2200);
    if (bad || !ID.test(d.id) || ![d.url, d.check].every(u => u.startsWith("https://"))) return fail(400, `Check the field: ${bad || "id, url or check"}`);
    const n = await run(env.DB, `INSERT INTO reels(id,day,n,job_id,company,title,role,who,location,region,url,check_url,deadline,hook,caption,changed_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
      ON CONFLICT(id) DO UPDATE SET job_id=excluded.job_id,company=excluded.company,title=excluded.title,role=excluded.role,who=excluded.who,location=excluded.location,region=excluded.region,url=excluded.url,check_url=excluded.check_url,
      deadline=excluded.deadline,hook=excluded.hook,caption=excluded.caption,changed_at=excluded.changed_at,status='review',note='',slot=NULL WHERE reels.status IN ('review','rejected','failed')`,
      d.id, d.id.slice(0, 10), +d.id.slice(11), d.job_id, d.company, d.title, d.role, d.who, d.location, String(d.region || ""), d.url, d.check, String(d.deadline || ""), d.hook, d.caption, Date.now());
    if (!n) return fail(409, "That reel is already approved or posted.");
    await put(env.DB, "base_url", url.origin); await log(env.DB, `New reel to review: ${d.company}, ${d.role}`); return json({ ok: true });
  }
  if (req.method !== "PUT") return fail(405, "Not allowed.");
  const size = Number(req.headers.get("content-length")); if (!size || size > MAX) return fail(413, "The file is empty or over 24 MB.");
  if (kind === "excel") { await env.MEDIA.put("excel", await req.arrayBuffer()); return json({ ok: true }); }
  if (kind !== "video" || !ID.test(id || "")) return fail(404, "Not found.");
  const r = await one(env.DB, "SELECT status FROM reels WHERE id=?", id);
  if (r && !["review", "rejected", "failed"].includes(r.status)) return fail(409, "That reel is already approved or posted.");
  await env.MEDIA.put(`video:${id}`, await req.arrayBuffer(), { expirationTtl: WEEKS2 }); return json({ ok: true });
}

async function webhook(req, env, url, ctx) {
  if (req.method === "GET") return env.WEBHOOK_VERIFY_TOKEN && url.searchParams.get("hub.mode") === "subscribe" && same(url.searchParams.get("hub.verify_token"), env.WEBHOOK_VERIFY_TOKEN) ? new Response(url.searchParams.get("hub.challenge")) : new Response("No", { status: 403 });
  const body = await req.text(), sig = req.headers.get("x-hub-signature-256") || ""; if (body.length > 200000) return new Response("Too big", { status: 413 });
  let ok = false; for (const s of [env.META_APP_SECRET, env.IG_APP_SECRET]) if (s && same(sig, "sha256=" + await hmac(s, body))) ok = true;
  if (!ok) return new Response("Bad signature", { status: 401 });
  let d; try { d = JSON.parse(body); } catch { return new Response("Bad request", { status: 400 }); }
  const cfg = await settings(env.DB); let n = 0;
  for (const e of [].concat(d).flatMap(x => x.entry || [])) for (const c of e.changes || (e.field ? [e] : [])) if (c.field === "comments") {
    const v = c.value || {}; n += await noteComment(env.DB, cfg, cfg.account, { id: v.id || v.comment_id, text: v.text, media: v.media?.id, user: v.from?.id, username: v.from?.username });
  }
  if (n) ctx.waitUntil((async () => { const ig = await client(env); if (ig) await sendDms(env, ig, cfg, 3); })());
  return new Response("ok");
}

async function api(req, env, url, ctx, [what, id, act]) {
  const db = env.DB, cfg = await settings(db);
  if (req.method === "GET") {
    if (what === "video") return video(req, env, id);
    if (what === "excel") { const b = await env.MEDIA.get("excel", "arrayBuffer"); return b ? new Response(b, { headers: { "content-type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "content-disposition": 'attachment; filename="jobs.xlsx"' } }) : fail(404, "The first Excel file arrives with the next daily job run."); }
    if (what === "home") {
      const [reels, dms, followers, logs] = await Promise.all([all(db, "SELECT * FROM reels ORDER BY day DESC,n LIMIT 150"), all(db, "SELECT reel_id,status,COUNT(*) n FROM dms GROUP BY reel_id,status"), all(db, "SELECT * FROM followers ORDER BY day DESC LIMIT 60"), all(db, "SELECT * FROM log ORDER BY at DESC LIMIT 25")]);
      const { account, base_url, ...rest } = cfg;
      return json({ reels, dms, followers, logs, settings: rest, username: account?.username || null, secrets: { token: !!env.IG_TOKEN, app: !!env.META_APP_SECRET, verify: !!env.WEBHOOK_VERIFY_TOKEN }, now: Date.now() });
    }
    return fail(404, "Not found.");
  }
  if (req.method !== "POST" || req.headers.get("origin") !== url.origin) return fail(403, "Not allowed.");
  const d = await req.json().catch(() => ({}));
  if (what === "connect") try { return json(await connect(env)); } catch (e) { return fail(400, e.message); }
  if (what === "refresh") { const ig = await client(env); if (!ig) return fail(400, "Connect Instagram first."); try { await run(db, "UPDATE reels SET synced_at=0"); await sync(env, ig); return json({ ok: true }); } catch (e) { return fail(502, e.message); } }
  if (what === "find") {
    const ig = await client(env); if (!ig) return fail(400, "Connect Instagram first.");
    try { const found = await adopt(env, ig); if (found) await poll(env, ig, cfg); return json({ found }); } catch (e) { return fail(502, e.message); }
  }
  if (what === "settings") {
    const ok = { practice: v => typeof v === "boolean", dms: v => typeof v === "boolean", keyword: v => /^[A-Za-z]{2,12}$/.test(v), slots: v => Array.isArray(v) && v.length > 0 && v.length <= 10 && v.every(s => /^([01]\d|2[0-3]):[0-5]\d$/.test(s)), dm_per_hour: v => Number.isInteger(v) && v > 0 && v <= 200, goal: v => Number.isInteger(v) && v > 0 };
    for (const [k, v] of Object.entries(d)) if (!ok[k]?.(v)) return fail(400, `That isn't a valid value for ${k}.`);
    for (const [k, v] of Object.entries(d)) await put(db, k, k === "keyword" ? v.toUpperCase() : v);
    return json({ ok: true });
  }
  if (what !== "reel" || !ID.test(id || "")) return fail(404, "Not found.");
  const r = await one(db, "SELECT * FROM reels WHERE id=?", id); if (!r) return fail(404, "That reel isn't here.");
  const move = (from, sql, ...a) => run(db, `UPDATE reels SET ${sql},changed_at=? WHERE id=? AND status IN (${from.map(x => `'${x}'`).join()})`, ...a, Date.now(), id);
  let n = 0;
  if (act === "approve") n = await move(["review", "rejected", "failed", "practised"], "status='approved',note='',slot=?", await freeSlot(db, cfg));
  else if (act === "now") n = await move(["review", "approved", "failed", "practised"], "status='approved',note='',slot=?", Date.now());
  else if (act === "reject") n = await move(["review", "approved", "failed", "practised"], "status='rejected',note='',slot=NULL");
  else if (act === "caption") { if (typeof d.caption !== "string" || !d.caption.trim() || d.caption.length > 2200) return fail(400, "A caption needs 1 to 2,200 characters."); n = await move(["review", "approved", "practised"], "caption=?", d.caption.trim()); }
  else if (act === "was_posted") {
    const ig = await client(env); if (!ig) return fail(400, "Connect Instagram first.");
    let m; try { m = (await ig.call(`${ig.id}/media`, { query: { fields: "id,caption,permalink,timestamp", limit: "15" } })).data?.find(x => (x.caption || "").trim().slice(0, 200) === r.caption.trim().slice(0, 200)); } catch (e) { return fail(502, e.message); }
    if (!m) return fail(404, "It isn't among your last 15 posts, so it looks like it did not go out.");
    n = await move(["needs_check"], "status='posted',note='',media_id=?,permalink=?,posted_at=?", m.id, m.permalink || "", Date.parse(m.timestamp) || Date.now());
  }
  else if (act === "not_posted") n = await move(["needs_check"], "status='review',note='It did not go out. Approve it to try again.',slot=NULL");
  else return fail(404, "Not found.");
  if (!n) return fail(409, "That reel has moved on. Refresh to see where it is.");
  if (act === "now") ctx.waitUntil((async () => { const ig = await client(env); if (ig) await publish(env, ig, cfg); })().catch(e => log(db, e.message)));
  return json({ reel: await one(db, "SELECT * FROM reels WHERE id=?", id) });
}

async function route(req, env, ctx) {
  const url = new URL(req.url), p = url.pathname.split("/").filter(Boolean);
  if (!env.APP_PASSWORD || env.APP_PASSWORD.length < 12) return new Response("Set APP_PASSWORD (12 characters or more) in this app's secrets.", { status: 503 });
  if (["go", "v", "api", "webhook"].includes(p[0])) await init(env.DB);
  if (p[0] === "webhook") return webhook(req, env, url, ctx);
  if (p[0] === "v") { const e = url.searchParams.get("e"); return Number(e) > Date.now() && same(url.searchParams.get("s"), await hmac(env.APP_PASSWORD, `video:${p[1]}:${e}`)) ? video(req, env, p[1]) : new Response("This link has expired.", { status: 403 }); }
  if (p[0] === "go") {
    const r = ID.test(p[1] || "") && await one(env.DB, "SELECT url,closed FROM reels WHERE id=? AND status='posted'", p[1]); if (!r) return new Response("This link isn't active.", { status: 404 });
    if (req.method === "GET" && !/bot|crawl|spider|facebookexternalhit|preview/i.test(req.headers.get("user-agent") || "")) ctx.waitUntil(run(env.DB, "UPDATE reels SET clicks=clicks+1 WHERE id=?", p[1]));
    return new Response(null, { status: 302, headers: { location: r.url, "cache-control": "no-store", "referrer-policy": "no-referrer" } });
  }
  if (p[0] === "api") {
    if (p[1] === "ingest") return ingest(req, env, url, p.slice(2));
    if (p[1] === "login" && req.method === "POST") return login(req, env, url);
    if (!await signedIn(req, env)) return fail(401, "Sign in first.");
    return api(req, env, url, ctx, p.slice(1));
  }
  return env.ASSETS.fetch(req);
}

export default {
  async fetch(req, env, ctx) {
    let r; try { r = await route(req, env, ctx); } catch (e) { console.error(e.message); r = fail(500, "Something went wrong. Try again."); }
    r = new Response(r.body, r); for (const [k, v] of Object.entries(SAFE)) r.headers.set(k, v); return r;
  },
  async scheduled(_, env) { await init(env.DB); await tick(env); },
};
