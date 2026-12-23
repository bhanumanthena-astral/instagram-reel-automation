// Turns an HTML reel into an MP4 with Chrome and ffmpeg. No packages needed (Node 22.4 or newer).
//   node render/render.mjs <folder with index.html> <variables.json> <out.mp4> [--workers 3]
//   node render/render.mjs <folder> <variables.json> <out folder> --stills 0.5,4,14     (quick look, JPEG only)
// If the variables hold "duration" and "warp" [[real second, design second], ...], the design is stretched to fit the voice.
// The page needs #root[data-duration][data-fps] and a paused GSAP timeline at window.__timelines.main.
import { spawn } from "node:child_process";
import { createServer } from "node:http";
import { existsSync, mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { extname, join, resolve, sep } from "node:path";

const args = process.argv.slice(2), opt = (n, d) => { const i = args.indexOf("--" + n); return i < 0 ? d : args.splice(i, 2)[1]; };
const stills = opt("stills"), workers = Math.max(1, Number(opt("workers", 3)));
const [dirArg, varsArg, outArg] = args;
if (!outArg) { console.error("Usage: node render/render.mjs <folder> <variables.json> <out> [--workers 3] [--stills 1,5]"); process.exit(2); }
const dir = resolve(dirArg), out = resolve(outArg), vars = JSON.parse(readFileSync(varsArg, "utf8"));
const sleep = ms => new Promise(r => setTimeout(r, ms));

const chrome = [process.env.CHROME_PATH, "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium",
  "C:/Program Files/Google/Chrome/Application/chrome.exe", "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe",
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"].find(p => p && existsSync(p));
if (!chrome) { console.error("Chrome wasn't found. Set CHROME_PATH."); process.exit(2); }

const TYPES = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css", ".woff2": "font/woff2", ".png": "image/png", ".jpg": "image/jpeg", ".svg": "image/svg+xml", ".json": "application/json", ".mp3": "audio/mpeg" };
const server = createServer((q, s) => {
  const f = resolve(dir, "." + decodeURIComponent(new URL(q.url, "http://x").pathname));
  if (!f.startsWith(dir + sep) || !existsSync(f)) { s.writeHead(404).end(); return; }
  s.writeHead(200, { "content-type": TYPES[extname(f)] || "application/octet-stream" }).end(readFileSync(f));
});
await new Promise(r => server.listen(0, "127.0.0.1", r));
const url = `http://127.0.0.1:${server.address().port}/index.html`;

// Runs before the page's own code: gives it the variables and a way to jump to any moment.
const RUNTIME = `(()=>{const given=${JSON.stringify(vars).replace(/</g, "\\u003c")};
window.__reel={getVariables(){const d=JSON.parse(document.documentElement.getAttribute("data-composition-variables")||"[]"),v={};
 for(const x of d){v[x.id]=given[x.id]??x.default;if(x.type==="color")document.documentElement.style.setProperty("--"+x.id,v[x.id]);}
 for(const k in given)if(!(k in v))v[k]=given[k];
 document.querySelectorAll("[data-var-text]").forEach(e=>e.textContent=v[e.dataset.varText]??"");return v;},
 seek(t){document.querySelectorAll(".clip").forEach(e=>{const a=+e.dataset.start||0,b=a+(+e.dataset.duration||1e9);e.style.visibility=t>=a&&t<b?"visible":"hidden";});
 const m=given.warp;if(m&&m.length>1){let i=1;while(i<m.length-1&&t>m[i][0])i++;const [a,x]=m[i-1],[b,y]=m[i];t=b>a?x+(y-x)*Math.min(1,Math.max(0,(t-a)/(b-a))):y;}
 window.__timelines.main.time(t,false);}};})()`;

const profile = mkdtempSync(join(tmpdir(), "reel-chrome-")), frames = mkdtempSync(join(tmpdir(), "reel-frames-"));
const browser = spawn(chrome, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "--no-first-run", "--no-default-browser-check", "--mute-audio", "--hide-scrollbars",
  "--force-color-profile=srgb", "--disable-background-timer-throttling", "--disable-renderer-backgrounding", "--disable-backgrounding-occluded-windows",
  ...(process.platform === "linux" ? ["--no-sandbox", "--disable-dev-shm-usage"] : []), "about:blank"], { stdio: "ignore" });

let code = 0;
try {
  const portFile = join(profile, "DevToolsActivePort");
  for (let i = 0; i < 150 && !existsSync(portFile); i++) await sleep(100);
  await sleep(100);
  const [port, path] = readFileSync(portFile, "utf8").trim().split("\n");
  const ws = new WebSocket(`ws://127.0.0.1:${port}${path}`), waiting = new Map(), problems = [];
  await new Promise((r, j) => { ws.onopen = r; ws.onerror = () => j(new Error("Couldn't talk to Chrome")); });
  let n = 0;
  ws.onmessage = m => {
    const d = JSON.parse(m.data), w = waiting.get(d.id);
    if (w) { waiting.delete(d.id); d.error ? w.j(new Error(d.error.message)) : w.r(d.result); }
    else if (d.method === "Runtime.exceptionThrown") problems.push(d.params.exceptionDetails.exception?.description || d.params.exceptionDetails.text);
  };
  const send = (method, params = {}, sessionId) => new Promise((r, j) => { const id = ++n; waiting.set(id, { r, j }); ws.send(JSON.stringify({ id, method, params, sessionId })); });

  async function open() {
    const { targetId } = await send("Target.createTarget", { url: "about:blank" });
    const { sessionId } = await send("Target.attachToTarget", { targetId, flatten: true });
    const s = (m, p) => send(m, p, sessionId);
    const run = async e => { const r = await s("Runtime.evaluate", { expression: e, awaitPromise: true, returnByValue: true }); if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text); return r.result.value; };
    await s("Page.enable"); await s("Runtime.enable");
    await s("Emulation.setDeviceMetricsOverride", { width: 1080, height: 1920, deviceScaleFactor: 1, mobile: false });
    await s("Page.addScriptToEvaluateOnNewDocument", { source: RUNTIME });
    await s("Page.navigate", { url });
    for (let i = 0; ; i++) { if (await run("document.readyState==='complete'&&!!window.__timelines?.main").catch(() => false)) break; if (i > 150 || problems.length) throw new Error("The reel page didn't start. " + problems.join("\n")); await sleep(100); }
    await run("document.fonts.ready.then(()=>new Promise(r=>setTimeout(r,150)))");
    return { run, async shot(t, file) { await run(`__reel.seek(${t})`); const { data } = await s("Page.captureScreenshot", { format: "jpeg", quality: 96, optimizeForSpeed: true }); writeFileSync(file, Buffer.from(data, "base64")); } };
  }

  const first = await open(), info = await first.run("({d:+document.querySelector('#root').dataset.duration,f:+document.querySelector('#root').dataset.fps||30})"), began = Date.now();
  if (Number(vars.duration) > 0) info.d = Number(vars.duration);      // the voice decides how long the reel is
  if (!(info.d >= 3 && info.d <= 90)) throw new Error("The reel must be 3 to 90 seconds long.");
  if (stills) {
    mkdirSync(out, { recursive: true });
    for (const t of stills.split(",").map(Number)) await first.shot(t, join(out, `at-${t.toFixed(2)}s.jpg`));
    console.log(`${stills.split(",").length} stills in ${((Date.now() - began) / 1000).toFixed(1)} s`);
  } else {
    const total = Math.round(info.d * info.f), pages = [first, ...await Promise.all(Array.from({ length: workers - 1 }, open))]; let next = 0, done = 0;
    await Promise.all(pages.map(async p => { while (next < total) { const i = next++; await p.shot(i / info.f, join(frames, `${String(i).padStart(5, "0")}.jpg`)); if (++done % 60 === 0) console.log(`Frame ${done} of ${total}`); } }));
    if (problems.length) throw new Error(problems.join("\n"));
    const ff = spawn("ffmpeg", ["-y", "-v", "error", "-framerate", String(info.f), "-i", join(frames, "%05d.jpg"), "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-maxrate", "8M", "-bufsize", "16M",
      "-vf", "scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv", "-movflags", "+faststart", out], { stdio: "inherit" });
    const c = await new Promise((r, j) => { ff.on("close", r); ff.on("error", j); }); if (c) throw new Error("ffmpeg failed");
    console.log(`Rendered ${total} frames in ${((Date.now() - began) / 1000).toFixed(0)} s: ${out}`);
  }
  if (problems.length) throw new Error(problems.join("\n"));
  await send("Browser.close").catch(() => {});
} catch (e) { console.error(String(e.message || e)); code = 1; }
browser.kill(); server.close(); await sleep(400);
for (const d of [profile, frames]) try { rmSync(d, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 }); } catch { }
process.exit(code);
