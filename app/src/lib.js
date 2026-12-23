const enc = new TextEncoder();
const hex = b => [...new Uint8Array(b)].map(x => x.toString(16).padStart(2, "0")).join("");
const key = (secret, use = ["sign"]) => crypto.subtle.importKey("raw", enc.encode(secret), { name: "HMAC", hash: "SHA-256" }, false, use);
export const hmac = async (secret, data) => hex(await crypto.subtle.sign("HMAC", await key(secret), typeof data === "string" ? enc.encode(data) : data));
export function same(a, b) { a = String(a); b = String(b); let d = a.length ^ b.length; for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i % (b.length || 1)); return d === 0; }

const aes = async s => crypto.subtle.importKey("raw", await crypto.subtle.digest("SHA-256", enc.encode("token:" + s)), "AES-GCM", false, ["encrypt", "decrypt"]);
export async function seal(secret, text) { const iv = crypto.getRandomValues(new Uint8Array(12)); return hex(iv) + "." + hex(await crypto.subtle.encrypt({ name: "AES-GCM", iv }, await aes(secret), enc.encode(text))); }
export async function unseal(secret, box) { const [iv, d] = box.split(".").map(h => Uint8Array.from(h.match(/../g), x => parseInt(x, 16))); return new TextDecoder().decode(await crypto.subtle.decrypt({ name: "AES-GCM", iv }, await aes(secret), d)); }

export const json = (o, status = 200, h = {}) => new Response(JSON.stringify(o), { status, headers: { "content-type": "application/json", "cache-control": "no-store", ...h } });
export const fail = (status, error) => json({ error }, status);

const SCHEMA = [
  "CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT)",
  `CREATE TABLE IF NOT EXISTS reels(id TEXT PRIMARY KEY, day TEXT, n INTEGER, job_id TEXT, company TEXT, title TEXT, role TEXT, who TEXT, location TEXT, region TEXT, url TEXT, check_url TEXT,
    deadline TEXT, hook TEXT, caption TEXT, status TEXT DEFAULT 'review', note TEXT DEFAULT '', slot INTEGER, container_id TEXT, media_id TEXT, permalink TEXT, posted_at INTEGER, changed_at INTEGER,
    closed INTEGER DEFAULT 0, checked_at INTEGER DEFAULT 0, polled_at INTEGER DEFAULT 0, synced_at INTEGER DEFAULT 0, clicks INTEGER DEFAULT 0, views INTEGER, reach INTEGER, likes INTEGER, comments INTEGER, shares INTEGER, saved INTEGER, watch INTEGER)`,
  "CREATE TABLE IF NOT EXISTS dms(comment_id TEXT PRIMARY KEY, reel_id TEXT, user_id TEXT, username TEXT, status TEXT DEFAULT 'waiting', note TEXT DEFAULT '', tries INTEGER DEFAULT 0, at INTEGER, sent_at INTEGER)",
  "CREATE UNIQUE INDEX IF NOT EXISTS one_dm ON dms(reel_id, user_id)",
  "CREATE INDEX IF NOT EXISTS dm_state ON dms(status, at)",
  "CREATE TABLE IF NOT EXISTS followers(day TEXT PRIMARY KEY, n INTEGER)",
  "CREATE TABLE IF NOT EXISTS logins(at INTEGER)",
  "CREATE TABLE IF NOT EXISTS log(at INTEGER, text TEXT)",
];
let ready;
export const init = db => ready ??= db.batch(SCHEMA.map(s => db.prepare(s))).catch(e => { ready = null; throw e; });
export const resetInit = () => { ready = null; };

export const all = async (db, q, ...a) => (await db.prepare(q).bind(...a).all()).results;
export const one = (db, q, ...a) => db.prepare(q).bind(...a).first();
export const run = async (db, q, ...a) => (await db.prepare(q).bind(...a).run()).meta.changes;
export const log = (db, text) => run(db, "INSERT INTO log VALUES(?,?)", Date.now(), String(text).slice(0, 400));

export const DEFAULTS = { practice: true, dms: false, keyword: "LINK", slots: ["08:30", "12:30", "17:00", "19:30", "21:30"], dm_per_hour: 60, goal: 1000 };
export async function settings(db) { const o = { ...DEFAULTS }; for (const r of await all(db, "SELECT k,v FROM settings")) o[r.k] = JSON.parse(r.v); return o; }
export const put = (db, k, v) => run(db, "INSERT INTO settings VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", k, JSON.stringify(v));

const IST = 330 * 60e3, DAY = 864e5;
export const istDay = (t = Date.now()) => new Date(t + IST).toISOString().slice(0, 10);
/** The next posting time nobody has taken, in milliseconds. */
export function nextSlot(slots, taken, now = Date.now()) {
  const start = Math.floor((now + IST) / DAY) * DAY - IST;
  for (let d = 0; d < 60; d++) for (const s of [...slots].sort()) {
    const [h, m] = s.split(":").map(Number), t = start + d * DAY + (h * 60 + m) * 60e3;
    if (t > now + 2 * 60e3 && !taken.includes(t)) return t;
  }
}
export const wants = (text, keyword) => new RegExp(`(?<![\\p{L}\\p{N}])${keyword.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}s?(?![\\p{L}\\p{N}])`, "iu").test(text || "");
