const $ = s => document.querySelector(s);
const el = (tag, props = {}, ...kids) => { const e = document.createElement(tag); for (const [k, v] of Object.entries(props)) k === "class" ? e.className = v : k.startsWith("on") ? e.addEventListener(k.slice(2), v) : k in e && k !== "list" ? e[k] = v : e.setAttribute(k, v); e.append(...kids.flat().filter(x => x != null && x !== false)); return e; };
const icon = d => { const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"); s.setAttribute("viewBox", "0 0 32 32"); s.setAttribute("aria-hidden", "true"); const p = document.createElementNS(s.namespaceURI, "path"); for (const [k, v] of Object.entries({ d, fill: "none", stroke: "currentColor", "stroke-width": 5, "stroke-linecap": "round", "stroke-linejoin": "round" })) p.setAttribute(k, v); s.append(p); return s; };
let data, timer;
const say = t => { $("#toast").textContent = t; $("#toast").classList.add("on"); clearTimeout(timer); timer = setTimeout(() => $("#toast").classList.remove("on"), 4200); };
async function api(path, body) {
  let r; try { r = await fetch("/api/" + path, body === undefined ? {} : { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) }); } catch { throw new Error("You seem to be offline. Try again."); }
  const d = await r.json().catch(() => ({})); if (r.status === 401 && path !== "login") { show(false); throw new Error("Sign in again."); } if (!r.ok) throw new Error(d.error || "That didn't work. Try again."); return d;
}
const act = (f, done) => async e => { const b = e.currentTarget; b.disabled = true; try { const r = await f(); if (done) say(typeof done === "function" ? done(r) : done); await load(); } catch (x) { say(x.message); } finally { b.disabled = false; } };
const when = t => t ? new Date(t).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" }) : "";
const num = n => n == null ? "–" : Number(n).toLocaleString("en-IN");
const WORDS = { review: "Waiting for you", approved: "Approved", uploading: "Instagram is processing it", publishing: "Posting now", posted: "Posted", practised: "Practice passed", rejected: "Rejected", expired: "Job closed", needs_check: "Needs you to look", failed: "Failed" };
const PLACE = { hyderabad: "Hyderabad", india: "India", international: "Outside India" };

function card(r) {
  const box = el("article", { class: "reel" }), vote = (a, msg) => act(async () => { const d = await api(`reel/${r.id}/${a}`, {}); box.classList.add("gone"); await new Promise(s => setTimeout(s, 220)); return d; }, msg);
  const text = el("textarea", { value: r.caption, "aria-label": "Caption", maxLength: 2200 });
  box.append(el("video", { src: `/api/video/${r.id}`, controls: true, playsInline: true, preload: "metadata", "aria-label": `Reel for ${r.company}, ${r.role}` }),
    el("div", {}, el("h2", {}, `${r.company}: ${r.role}`), r.note && el("p", { class: "note" }, r.note),
      el("dl", {}, el("dt", {}, "Where"), el("dd", {}, r.location), el("dt", {}, "Who"), el("dd", {}, r.who), el("dt", {}, "Apply by"), el("dd", {}, r.deadline || "Not stated"), el("dt", {}, "Posting"), el("dd", {}, el("a", { href: r.url, target: "_blank", rel: "noopener noreferrer" }, "Open the original job"))),
      el("details", {}, el("summary", {}, "Read or edit the caption"), text, el("p", {}, el("button", { onclick: act(() => api(`reel/${r.id}/caption`, { caption: text.value }), "Caption saved") }, "Save caption"))),
      el("div", { class: "vote" }, el("button", { class: "yes", onclick: vote("approve", d => `Approved. It goes out ${when(d.reel.slot)}`) }, icon("M5 17l8 8L27 8"), "Approve"), el("button", { class: "no", onclick: vote("reject", "Rejected") }, icon("M7 7l18 18M25 7L7 25"), "Reject"),
        el("button", { onclick: e => { if (!data.settings.practice && !confirm(`Post ${r.company}: ${r.role} to Instagram now?`)) return; vote("now", data.settings.practice ? "Practice run started" : "Sending it to Instagram")(e); } }, data.settings.practice ? "Practice now" : "Post now"))));
  return box;
}
const empty = (h, p, ...more) => el("div", { class: "empty" }, el("h2", {}, h), el("p", {}, p), ...more);
const voiceCost = u => {
  if (!u) return [el("p", {}, "No voice cost has been sent here yet. It arrives with the next reel.")];
  const month = new Date(Date.now() + 198e5).toISOString().slice(0, 7), used = u.month === month ? u.rupees : 0, chars = u.month === month ? u.characters : 0;
  return [el("p", {}, el("b", {}, `₹${used.toFixed(2)} of ₹${num(u.limit)}`), " used this month"), el("meter", { min: 0, max: u.limit, value: used, high: u.limit * .8, "aria-label": "Voice budget used" }), el("p", { class: "sub" }, `${num(chars)} characters, before GST. New voice stops at the limit. Updated ${when(u.at)}.`)];
};
const PAGES = {
  today() {
    const l = data.reels.filter(r => r.status === "review"), look = data.reels.filter(r => r.status === "needs_check");
    return [el("h1", {}, l.length ? `${l.length} reel${l.length > 1 ? "s" : ""} to review` : "Nothing to review"), el("p", { class: "sub" }, "Approve books the next free time. Reject keeps it off Instagram."),
      data.username && el("p", {}, el("button", { onclick: act(() => api("find", {}), d => d.found ? `Found ${d.found}. Comments on ${d.found > 1 ? "them" : "it"} get answered now` : "No new match. Use the reel's own caption when you post by hand") }, "I posted one by hand")),
      look.map(r => empty(`Did ${r.company}: ${r.role} go out?`, r.note, el("div", { class: "row" }, el("button", { class: "go", onclick: act(() => api(`reel/${r.id}/was_posted`, {}), "Found it on Instagram") }, "Yes, it's live"), el("button", { onclick: act(() => api(`reel/${r.id}/not_posted`, {}), "Back in review") }, "No, it isn't there")))),
      l.length ? el("div", { class: "deck" }, l.map(card)) : !look.length && empty("The next five are on their way", "New reels appear here after the daily run finishes.", el("a", { class: "btn", href: "/api/excel" }, "Download the latest jobs (Excel)"))];
  },
  queue() {
    const l = data.reels.filter(r => r.status !== "review").sort((a, b) => (b.slot || b.posted_at || b.changed_at) - (a.slot || a.posted_at || a.changed_at));
    return [el("h1", {}, "Queue"), el("p", { class: "sub" }, "Everything you've decided on, newest first. Times are in IST."), l.length ? el("div", { class: "list" }, l.map(r => el("div", { class: "item" }, el("b", {}, WORDS[r.status]), el("div", {}, el("b", {}, `${r.company}: ${r.role}`), el("p", { class: "sub" }, [r.status === "posted" ? when(r.posted_at) : r.status === "approved" ? when(r.slot) : "", r.note, r.closed ? "The job has closed since" : ""].filter(Boolean).join(". "))),
      el("div", { class: "row" }, r.permalink && el("a", { class: "btn", href: r.permalink, target: "_blank", rel: "noopener noreferrer" }, "See post"), ["failed", "practised", "rejected"].includes(r.status) && el("button", { onclick: act(() => api(`reel/${r.id}/approve`, {}), d => `Goes out ${when(d.reel.slot)}`) }, "Approve again"), r.status === "approved" && el("button", { onclick: act(() => api(`reel/${r.id}/reject`, {}), "Taken out of the queue") }, "Take out"))))) : empty("No reels decided yet", "Approve one in Review and it shows up here with its posting time.")];
  },
  results() {
    const f = data.followers, now = f[0]?.n, week = f.find(x => Date.now() - Date.parse(x.day) >= 6.5 * 864e5) || f.at(-1), p = data.reels.filter(r => r.status === "posted"), sum = k => p.reduce((a, r) => a + (r[k] || 0), 0), dm = (s, id) => data.dms.filter(d => s.includes(d.status) && (!id || d.reel_id === id)).reduce((a, d) => a + d.n, 0);
    return [el("div", { class: "row", style: "justify-content:space-between" }, el("h1", {}, "Results"), el("button", { onclick: act(() => api("refresh", {}), "Numbers updated") }, "Update numbers")),
      el("div", { class: "big" }, el("div", { class: now == null ? "" : "lead" }, el("b", {}, now == null ? "No count yet" : num(now)), el("span", {}, `followers. Goal: ${num(data.settings.goal)}`)), [["Gained this week", now == null ? null : now - week.n], ["Views", sum("views")], ["Comments", sum("comments")], ["DMs sent", dm(["sent"])], ["DMs waiting", dm(["waiting"])], ["DMs failed", dm(["failed", "unsure"])], ["Apply link opens", sum("clicks")]].map(([t, n]) => el("div", {}, el("b", {}, num(n)), el("span", {}, t)))),
      p.length ? el("div", { class: "scroll", tabIndex: 0, role: "region", "aria-label": "Results for each reel" }, el("table", {}, el("thead", {}, el("tr", {}, ["Reel", "Views", "Reach", "Watched", "Likes", "Comments", "Saves", "Shares", "DMs", "Link opens"].map(t => el("th", { scope: "col" }, t)))),
        el("tbody", {}, p.map(r => el("tr", {}, el("td", {}, el("b", {}, `${r.company}: ${r.role}`), el("br"), when(r.posted_at)), [num(r.views), num(r.reach), r.watch == null ? "–" : (r.watch / 1000).toFixed(1) + " s", num(r.likes), num(r.comments), num(r.saved), num(r.shares), num(dm(["sent"], r.id)), num(r.clicks)].map(x => el("td", {}, x))))))) : empty("No posts yet", "Numbers appear within an hour of your first post.")];
  },
  settings() {
    const s = data.settings, sw = (k, label, help, ask) => el("div", {}, el("label", { class: "switch" }, el("input", { type: "checkbox", checked: k === "practice" ? !s[k] : s[k], onchange: async e => { const on = e.target.checked; if (on && !confirm(ask)) { e.target.checked = false; return; } try { await api("settings", { [k]: k === "practice" ? !on : on }); say("Saved"); } catch (x) { say(x.message); } await load(); } }), label), el("p", { class: "sub" }, help));
    const slots = el("input", { id: "slots", value: s.slots.join(", ") }), word = el("input", { id: "word", value: s.keyword }), goal = el("input", { id: "goal", type: "number", min: 1, value: s.goal }), cap = el("input", { id: "cap", type: "number", min: 1, max: 200, value: s.dm_per_hour });
    const miss = [!data.secrets.token && "IG_TOKEN", !data.secrets.app && "META_APP_SECRET", !data.secrets.verify && "WEBHOOK_VERIFY_TOKEN"].filter(Boolean);
    return [el("h1", {}, "Settings"),
      el("section", { class: "set" }, el("h2", {}, "Instagram"), el("p", {}, data.username ? `Connected to @${data.username}` : "Not connected"), miss.length > 0 && el("p", { class: "note" }, `Still missing in Cloudflare: ${miss.join(", ")}`), s.webhook && el("p", { class: "sub" }, s.webhook === "on" ? "Comment alerts are on. New comments are also checked every 5 minutes." : `Comment alerts aren't on (${s.webhook}). New comments are still checked every 5 minutes.`), el("div", {}, el("button", { class: "go", onclick: act(() => api("connect", {}), d => `Connected to @${d.username}`) }, data.username ? "Connect again" : "Connect Instagram"))),
      el("section", { class: "set" }, el("h2", {}, "What goes live"), sw("practice", "Post to Instagram for real", "While this is off, approved reels go through a practice run and nothing is published.", "Turn on real posting? Approved reels will go out publicly at their times."), sw("dms", "Send the job link by DM", `When someone comments ${s.keyword}, they get the apply link once. Comments wait here while this is off.`, "Turn on DMs? People who commented in the last 7 days will start getting messages.")),
      el("form", { class: "set", onsubmit: async e => { e.preventDefault(); try { await api("settings", { slots: slots.value.split(",").map(x => x.trim()).filter(Boolean), keyword: word.value.trim(), goal: +goal.value, dm_per_hour: +cap.value }); say("Saved"); await load(); } catch (x) { say(x.message); } } }, el("h2", {}, "Posting"), el("label", { htmlFor: "slots" }, "Posting times in IST, separated by commas"), slots, el("label", { htmlFor: "word" }, "Comment word. Change it in settings.json on GitHub too"), word, el("label", { htmlFor: "cap" }, "Most DMs in an hour"), cap, el("label", { htmlFor: "goal" }, "Follower goal"), goal, el("div", {}, el("button", { class: "go" }, "Save posting settings"))),
      el("section", { class: "set" }, el("h2", {}, "Voice cost"), ...voiceCost(s.voice_usage)),
      el("section", { class: "set" }, el("h2", {}, "Jobs file"), el("div", {}, el("a", { class: "btn", href: "/api/excel" }, "Download the latest jobs (Excel)"))),
      el("section", { class: "set" }, el("h2", {}, "What happened lately"), data.logs.length ? el("ul", { class: "log" }, data.logs.map(l => el("li", {}, `${when(l.at)}: ${l.text}`))) : el("p", {}, "Nothing yet."))];
  },
};
function draw() {
  const p = PAGES[location.hash.slice(1)] ? location.hash.slice(1) : "today"; document.querySelectorAll("nav a").forEach(a => a.hash === "#" + p ? a.setAttribute("aria-current", "page") : a.removeAttribute("aria-current"));
  $("#mode").className = data.settings.practice ? "" : "live"; $("#mode").textContent = data.settings.practice ? "Practice mode is on. Nothing gets posted." : "Live. Approved reels go out on Instagram.";
  $("#view").replaceChildren(...PAGES[p]().flat().filter(Boolean));
}
function show(inside) { $("#login").hidden = inside; $("#app").hidden = !inside; if (!inside) $("#pw").focus(); }
async function load() { data = await api("home"); show(true); draw(); }
const peek = on => { $("#pw").type = on ? "text" : "password"; $("#eye").setAttribute("aria-pressed", on); $("#eye").setAttribute("aria-label", on ? "Hide password" : "Show password"); };
$("#eye").addEventListener("click", () => { peek($("#pw").type === "password"); $("#pw").focus(); });
$("#login form").addEventListener("submit", async e => { e.preventDefault(); const m = $("#login [role=alert]"); m.textContent = ""; try { await api("login", { password: $("#pw").value }); $("#pw").value = ""; peek(false); await load(); } catch (x) { m.textContent = x.message; } });
addEventListener("hashchange", () => { if (data) { draw(); scrollTo(0, 0); $("#view").focus({ preventScroll: true }); } });
load().catch(e => { if ($("#login").hidden) { show(true); $("#view").replaceChildren(empty("The app couldn't load", e.message, el("button", { class: "go", onclick: () => location.reload() }, "Try again"))); } });
