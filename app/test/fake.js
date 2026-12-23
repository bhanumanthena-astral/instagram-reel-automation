// Stands in for Cloudflare on this computer: a real SQLite database, storage in memory, and a pretend Instagram.
import { DatabaseSync } from "node:sqlite";
import { readFileSync, existsSync } from "node:fs";
const plain = r => r && { ...r };
export function makeEnv() {
  const d = new DatabaseSync(":memory:"), kv = new Map();
  const stmt = (q, a = []) => ({ bind: (...x) => stmt(q, x), all: async () => ({ results: d.prepare(q).all(...a).map(plain) }), first: async () => plain(d.prepare(q).get(...a)) ?? null, run: async () => ({ meta: { changes: Number(d.prepare(q).run(...a).changes) } }) });
  const T = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".woff2": "font/woff2" };
  return { APP_PASSWORD: "correct-horse-battery", INGEST_TOKEN: "upload-token-123", META_APP_SECRET: "meta-secret", WEBHOOK_VERIFY_TOKEN: "verify-me", IG_TOKEN: "ig-token",
    DB: { prepare: q => stmt(q), batch: async l => { for (const s of l) await s.run(); } },
    MEDIA: { get: async k => kv.get(k) ?? null, put: async (k, v) => void kv.set(k, v), delete: async k => void kv.delete(k) },
    ASSETS: { fetch: async r => { let p = new URL(r.url).pathname; if (p === "/") p = "/index.html"; const f = new URL("../public" + (/\.\w+$/.test(p) ? p : p + ".html"), import.meta.url); return existsSync(f) ? new Response(readFileSync(f), { headers: { "content-type": T[/\.\w+$/.exec(f.pathname)[0]] || "application/octet-stream" } }) : new Response("Not found", { status: 404 }); } } };
}
export function fakeInstagram(over = {}) {
  const calls = [], real = globalThis.fetch;
  globalThis.fetch = async (u, o = {}) => {
    const url = new URL(u), p = url.pathname.replace("/v27.0/", ""), m = o.method || "GET", body = o.body && JSON.parse(o.body), k = `${m} ${p}`; calls.push({ k, url: String(url), body, auth: o.headers?.authorization });
    for (const [re, f] of Object.entries(over)) if (new RegExp(re).test(k)) { const r = await f(body, url); if (r instanceof Response) return r; return Response.json(r); }
    if (url.host === "jobs.test") return Response.json({});
    if (k === "GET me/assigned_instagram_accounts") return Response.json({ data: [{ id: "900", username: "jobspage" }] });
    if (k === "POST 900/subscribed_apps") return Response.json({ success: true });
    if (k === "POST 900/media") return Response.json({ id: "c1" });
    if (k === "GET c1") return Response.json({ status_code: "FINISHED" });
    if (k === "POST 900/media_publish") return Response.json({ id: "m1" });
    if (k === "GET m1") return Response.json({ permalink: "https://instagram.test/p/1" });
    if (k === "POST 900/messages") return Response.json({ message_id: "x" });
    if (k === "GET m1/comments") return Response.json({ data: [] });
    if (k === "GET m1/insights") return Response.json({ data: [{ name: "views", values: [{ value: 321 }] }, { name: "ig_reels_avg_watch_time", values: [{ value: 6400 }] }] });
    if (k === "GET 900") return Response.json({ followers_count: 42 });
    return Response.json({ error: { message: `no fake for ${k}` } }, { status: 400 });
  };
  return { calls, count: re => calls.filter(c => re.test(c.k)).length, stop: () => { globalThis.fetch = real; } };
}
