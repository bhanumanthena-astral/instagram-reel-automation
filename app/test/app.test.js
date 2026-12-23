import { afterEach, beforeEach, test } from "node:test";
import assert from "node:assert/strict";
import app from "../src/index.js";
import { hmac, nextSlot, one, put, resetInit, run, settings, wants } from "../src/lib.js";
import { message, tick } from "../src/work.js";
import { fakeInstagram, makeEnv } from "./fake.js";

const O = "https://app.test", META = { id: "2026-12-23-1", job_id: "gh:x:1", company: "Visa", title: "Data Engineer", role: "Data Engineer", who: "6 to 24 months", location: "Bengaluru, India", region: "india", url: "https://jobs.test/apply", check: "https://jobs.test/1", hook: "h", caption: "Comment LINK" };
let env, ig, cookie, pending;
const call = async (path, o = {}) => { pending = []; const r = await app.fetch(new Request(O + path, o), env, { waitUntil: p => pending.push(p) }); await Promise.all(pending); return r; };
const post = (path, body = {}, h = {}) => call(path, { method: "POST", body: JSON.stringify(body), headers: { origin: O, cookie, ...h } });
const up = { authorization: "Bearer upload-token-123" };
const addReel = async (x = {}) => { const m = { ...META, ...x }; await call(`/api/ingest/video/${m.id}`, { method: "PUT", body: new Uint8Array(1000).fill(7), headers: { ...up, "content-length": "1000" } }); return call("/api/ingest/reel", { method: "POST", body: JSON.stringify(m), headers: up }); };
const status = async (id = META.id) => (await one(env.DB, "SELECT * FROM reels WHERE id=?", id));
const live = () => put(env.DB, "practice", false);
const hook = async (v, secret = "meta-secret", wrap = c => ({ changes: [c] })) => { const b = JSON.stringify({ object: "instagram", entry: [{ id: "900", ...wrap({ field: "comments", value: v }) }] }); return call("/webhook", { method: "POST", body: b, headers: { "x-hub-signature-256": "sha256=" + await hmac(secret, b) } }); };
const comment = (id, user = "u1", text = "link please") => ({ id, text, from: { id: user, username: user }, media: { id: "m1" } });
async function posted() { await live(); await addReel(); await post(`/api/reel/${META.id}/now`); await tick(env, 30); assert.equal((await status()).status, "posted"); }

beforeEach(async () => { resetInit(); env = makeEnv(); ig = fakeInstagram(); const r = await call("/api/login", { method: "POST", body: JSON.stringify({ password: env.APP_PASSWORD }) }); cookie = r.headers.get("set-cookie").split(";")[0]; assert.equal((await post("/api/connect")).status, 200); });
afterEach(() => ig.stop());

test("nothing private opens without signing in", async () => {
  for (const p of ["/api/home", "/api/excel", `/api/video/${META.id}`]) assert.equal((await call(p)).status, 401);
  assert.equal((await call("/api/home", { headers: { cookie: "jr=9999999999999.bad" } })).status, 401);
  assert.equal((await post("/api/settings", { practice: false }, { origin: "https://evil.test" })).status, 403);
});
test("wrong passwords are limited", async () => { let s; for (let i = 0; i < 9; i++) s = (await call("/api/login", { method: "POST", body: '{"password":"no"}' })).status; assert.equal(s, 429); });
test("uploads need the token, https links and a sane size", async () => {
  assert.equal((await call("/api/ingest/reel", { method: "POST", body: JSON.stringify(META), headers: { authorization: "Bearer no" } })).status, 401);
  assert.equal((await addReel({ url: "javascript:alert(1)" })).status, 400);
  assert.equal((await call(`/api/ingest/video/${META.id}`, { method: "PUT", body: "x", headers: { ...up, "content-length": "99000000" } })).status, 413);
  assert.equal((await addReel()).status, 200);
});
test("nothing goes out before a tick", async () => { await live(); await addReel(); await tick(env, 30); assert.equal((await status()).status, "review"); assert.equal(ig.count(/POST 900\/media/), 0); });
test("X rejects and it never posts", async () => { await live(); await addReel(); await post(`/api/reel/${META.id}/reject`); await run(env.DB, "UPDATE reels SET slot=1"); await tick(env, 30); assert.equal((await status()).status, "rejected"); });
test("practice mode does everything except publish", async () => { await addReel(); await post(`/api/reel/${META.id}/now`); await tick(env, 30); assert.equal((await status()).status, "practised"); assert.equal(ig.count(/POST 900\/media$/), 1); assert.equal(ig.count(/media_publish/), 0); });
test("a tick posts once, however often the clock runs", async () => { await posted(); await tick(env, 30); await tick(env, 30); assert.equal(ig.count(/media_publish/), 1); assert.equal((await addReel()).status, 409); });
test("a tick books the next free time", async () => { await addReel(); await addReel({ id: "2026-12-23-2" }); await post(`/api/reel/${META.id}/approve`); await post("/api/reel/2026-12-23-2/approve"); const [a, b] = [await status(), await status("2026-12-23-2")]; assert.ok(a.slot > Date.now() && b.slot > a.slot); });
test("a dropped connection while publishing is never retried", async () => {
  ig.stop(); ig = fakeInstagram({ "media_publish": () => { throw new Error("gone"); } }); await live(); await addReel(); await post(`/api/reel/${META.id}/now`); await tick(env, 30); await tick(env, 30);
  assert.equal((await status()).status, "needs_check"); assert.equal(ig.count(/media_publish/), 1);
});
test("closed jobs don't post, unreachable sites wait", async () => {
  ig.stop(); let code = 503; ig = fakeInstagram({ "GET /1$": () => new Response("", { status: code }) }); await live(); await addReel(); await post(`/api/reel/${META.id}/now`);
  assert.equal((await status()).status, "approved"); code = 404; await tick(env, 30); assert.equal((await status()).status, "expired"); assert.equal(ig.count(/POST/), 0);
});
test("missed times move on instead of bursting", async () => { await live(); await addReel(); await post(`/api/reel/${META.id}/approve`); await run(env.DB, "UPDATE reels SET slot=?", Date.now() - 3 * 36e5); await tick(env, 30); assert.ok((await status()).slot > Date.now()); });
test("the video link is signed, expires, and serves ranges", async () => {
  await addReel(); await post(`/api/reel/${META.id}/now`); const u = new URL(ig.calls.find(c => c.k === "POST 900/media").body.video_url), p = u.pathname + u.search;
  assert.equal((await call(p)).status, 200); const r = await call(p, { headers: { range: "bytes=10-19" } }); assert.equal(r.status, 206); assert.equal((await r.arrayBuffer()).byteLength, 10);
  assert.equal((await call(p.replace("-1?", "-2?"))).status, 403); assert.equal((await call(p.replace(/e=\d+/, "e=1"))).status, 403);
});
test("one person gets one DM, from either payload shape", async () => {
  await posted(); await put(env.DB, "dms", true); await hook(comment("1")); await hook(comment("1")); await hook(comment("2")); await hook(comment("3", "u2"), "meta-secret", c => c); await hook(comment("4", "u3", "blinking lights")); await hook(comment("5", "900"));
  assert.equal(ig.count(/messages/), 2); const m = ig.calls.find(c => /messages/.test(c.k)).body; assert.deepEqual(m.recipient, { comment_id: "1" }); assert.match(m.message.text, /Bengaluru, India[\s\S]*https:\/\/app\.test\/go\/2026-12-23-1/);
});
test("a reel posted by hand is found and its comments are answered", async () => {
  const caption = "Visa: Data Engineer\n\nYou'd build data pipelines.\n\nComment LINK and I'll DM you the official apply link.", timestamp = new Date().toISOString();
  ig.stop(); ig = fakeInstagram({ "GET 900/media": () => ({ data: [{ id: "x9", caption: "Holiday photo", timestamp }, { id: "m1", caption: caption.replace(/\n\n/g, " \n"), permalink: "https://ig.test/p/1", timestamp }] }) });
  await addReel({ day: "", id: `${new Date(Date.now() + 198e5).toISOString().slice(0, 10)}-1`, caption }); await put(env.DB, "dms", true);
  await tick(env, 30); await tick(env, 30); const r = await one(env.DB, "SELECT * FROM reels"); assert.equal(r.status, "posted"); assert.equal(r.media_id, "m1");
  assert.equal(ig.count(/POST 900\/media/), 0); await hook(comment("1")); assert.equal(ig.count(/messages/), 1);
  assert.deepEqual(await (await post("/api/find")).json(), { found: 0 });
});
test("a rewritten caption still matches, but only when it names one reel", async () => {
  const day = new Date(Date.now() + 198e5).toISOString().slice(0, 10), timestamp = new Date().toISOString(), text = { v: "Amazon has opened its SDE Intern role for 2028 graduates." };
  ig.stop(); ig = fakeInstagram({ "GET 900/media": () => ({ data: [{ id: "m1", caption: text.v, timestamp }] }) });
  await addReel({ id: `${day}-1`, company: "Amazon", role: "SDE Intern" }); await addReel({ id: `${day}-2`, company: "Visa", role: "Data Engineer" });
  text.v = "Amazon jobs are open. SDE Internship news."; await tick(env, 30); assert.equal((await status(`${day}-1`)).status, "review");
  text.v = "Amazon has opened its SDE Intern role for 2028 graduates."; await tick(env, 30); assert.equal((await status(`${day}-1`)).media_id, "m1"); assert.equal((await status(`${day}-2`)).status, "review");
});
test("forged comment alerts are refused", async () => { await posted(); assert.equal((await hook(comment("1"), "wrong")).status, 401); });
test("comments found by checking are answered once DMs are on", async () => {
  ig.stop(); ig = fakeInstagram({ "GET m1/comments": () => ({ data: [{ id: "7", text: "LINK", username: "u7", timestamp: new Date().toISOString() }] }) }); await posted(); assert.equal(ig.count(/messages/), 0);
  await put(env.DB, "dms", true); await tick(env, 30); await tick(env, 30); assert.equal(ig.count(/messages/), 1);
});
test("DMs stop at the hourly limit and pause when Instagram says so", async () => {
  await posted(); await put(env.DB, "dms", true); await put(env.DB, "dm_per_hour", 2); for (let i = 0; i < 5; i++) await hook(comment("c" + i, "p" + i)); assert.equal(ig.count(/messages/), 2);
  ig.stop(); ig = fakeInstagram({ messages: () => Response.json({ error: { message: "slow", code: 613 } }, { status: 400 }) }); await put(env.DB, "dm_per_hour", 60); await tick(env, 30); await tick(env, 30); assert.equal(ig.count(/messages/), 1);
});
test("the apply link counts people, not robots", async () => {
  await posted(); const r = await call(`/go/${META.id}`); assert.equal(r.headers.get("location"), META.url); await call(`/go/${META.id}`, { headers: { "user-agent": "facebookexternalhit/1.1" } }); assert.equal((await status()).clicks, 1); assert.equal((await call("/go/2020-01-01-1")).status, 404);
});
test("numbers and followers are saved", async () => { await posted(); await tick(env, 1); const s = await status(); assert.equal(s.views, 321); assert.equal(s.watch, 6400); assert.equal((await one(env.DB, "SELECT n FROM followers")).n, 42); });
test("the Instagram token never leaks", async () => { const t = await (await call("/api/home", { headers: { cookie } })).text(); assert.ok(!t.includes("ig-token") && !t.includes("box")); assert.ok(!JSON.stringify(await settings(env.DB)).includes("ig-token")); assert.ok(ig.calls.every(c => !c.url.includes("ig-token"))); });
test("voice totals need the token and show in the app", async () => {
  const send = (b, h = up) => call("/api/ingest/usage", { method: "POST", body: JSON.stringify(b), headers: h }), good = { month: "2026-12", characters: 780, rupees: 2.34, limit: 100, key: "secret-thing" };
  assert.equal((await send(good, {})).status, 401); assert.equal((await send({ ...good, rupees: "x" })).status, 400); assert.equal((await send(good)).status, 200);
  const t = await (await call("/api/home", { headers: { cookie } })).text(); assert.equal(JSON.parse(t).settings.voice_usage.rupees, 2.34); assert.ok(!t.includes("secret-thing"));
});
test("webhook sign-up check", async () => { assert.equal(await (await call("/webhook?hub.mode=subscribe&hub.verify_token=verify-me&hub.challenge=42")).text(), "42"); assert.equal((await call("/webhook?hub.mode=subscribe&hub.verify_token=no&hub.challenge=42")).status, 403); });
test("keyword and times", () => { assert.ok(wants("LINK!", "LINK") && wants("send links", "LINK") && !wants("linkedin", "LINK")); const now = Date.parse("2026-12-23T03:30:00Z"); assert.equal(new Date(nextSlot(["08:30", "12:30"], [], now)).toISOString(), "2026-12-23T07:00:00.000Z"); assert.match(message({ closed: 1, company: "A", role: "B" }), /closed/); });
