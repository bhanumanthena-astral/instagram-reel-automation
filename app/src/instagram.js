import { all, log, one, put, run, seal, settings, unseal, istDay } from "./lib.js";
const V = "v27.0", UNIFIED = "https://graph.facebook.com", DIRECT = "https://graph.instagram.com";

/** Calls Instagram. The token travels in a header, so it never shows up in an address or a log. */
async function call(host, token, path, { method = "GET", query, body } = {}) {
  const u = new URL(`${host}/${V}/${path}`); for (const [k, v] of Object.entries(query || {})) u.searchParams.set(k, v);
  let r, d;
  try { r = await fetch(u, { method, headers: { authorization: `Bearer ${token}`, ...(body ? { "content-type": "application/json" } : {}) }, body: body && JSON.stringify(body), signal: AbortSignal.timeout(20e3) }); d = await r.json(); }
  catch { throw Object.assign(new Error("Instagram didn't answer"), { unsure: true }); }
  if (!r.ok || d.error) throw Object.assign(new Error((d.error?.error_user_msg || d.error?.message || `Instagram said ${r.status}`).slice(0, 250)), { code: d.error?.code, unsure: r.status >= 500 });
  return d;
}

export async function connect(env) {
  const token = env.IG_TOKEN; if (!token) throw new Error("Add IG_TOKEN to the app's secrets in Cloudflare first.");
  let acc, reason;
  try { const d = await call(UNIFIED, token, "me/assigned_instagram_accounts", { query: { fields: "id,username" } }); if (d.data?.[0]) acc = { host: UNIFIED, id: d.data[0].id, username: d.data[0].username }; } catch (e) { reason = e.message; }
  if (!acc) try { const d = await call(DIRECT, token, "me", { query: { fields: "user_id,username" } }); acc = { host: DIRECT, id: d.user_id, username: d.username }; } catch (e) { throw new Error(`Instagram refused the token: ${reason || e.message}`); }
  acc.box = await seal(env.APP_PASSWORD, token); acc.at = Date.now();
  await put(env.DB, "account", acc);
  let hook = "on";
  try { await call(acc.host, token, `${acc.id}/subscribed_apps`, { method: "POST", query: { subscribed_fields: "comments" } }); } catch (e) { hook = e.message; }
  await put(env.DB, "webhook", hook); await log(env.DB, `Connected @${acc.username}`);
  return { username: acc.username, webhook: hook };
}

export async function client(env) {
  const acc = (await settings(env.DB)).account; if (!acc) return null;
  let token; try { token = await unseal(env.APP_PASSWORD, acc.box); } catch { return null; }
  return { ...acc, token, call: (p, o) => call(acc.host, token, p, o) };
}

/** Tokens from the older login last 60 days, so they are renewed every two weeks. */
export async function renew(env, ig) {
  if (ig.host !== DIRECT || Date.now() - ig.at < 14 * 864e5) return;
  const d = await ig.call("refresh_access_token", { query: { grant_type: "ig_refresh_token" } });
  const { token, call: _, ...acc } = ig; await put(env.DB, "account", { ...acc, box: await seal(env.APP_PASSWORD, d.access_token), at: Date.now() });
}

export async function sync(env, ig) {
  const me = await ig.call(ig.id, { query: { fields: "followers_count" } });
  if (me.followers_count != null) await run(env.DB, "INSERT INTO followers VALUES(?,?) ON CONFLICT(day) DO UPDATE SET n=excluded.n", istDay(), me.followers_count);
  for (const r of await all(env.DB, "SELECT id,media_id FROM reels WHERE status='posted' AND posted_at>? AND synced_at<? ORDER BY synced_at LIMIT 5", Date.now() - 30 * 864e5, Date.now() - 55 * 60e3)) {
    const m = {};
    try { for (const x of (await ig.call(`${r.media_id}/insights`, { query: { metric: "views,reach,likes,comments,shares,saved,ig_reels_avg_watch_time" } })).data) m[x.name] = x.total_value?.value ?? x.values?.[0]?.value ?? null; }
    catch (e) { await log(env.DB, `Couldn't read the numbers for ${r.id}: ${e.message}`); await run(env.DB, "UPDATE reels SET synced_at=? WHERE id=?", Date.now(), r.id); continue; }
    await run(env.DB, "UPDATE reels SET views=?,reach=?,likes=?,comments=?,shares=?,saved=?,watch=?,synced_at=? WHERE id=?", m.views ?? null, m.reach ?? null, m.likes ?? null, m.comments ?? null, m.shares ?? null, m.saved ?? null, m.ig_reels_avg_watch_time ?? null, Date.now(), r.id);
  }
}
