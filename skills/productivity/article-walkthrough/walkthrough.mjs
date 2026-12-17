#!/usr/bin/env node
// Article URL -> the page in its own style, narrated in the active (or requested) voices of voices.json, with synced
// highlight, auto-scroll and a voice switch that keeps your place.
// Usage: walkthrough.mjs <url> [--voices female,male] [--voice female] [--out ~/Walkthroughs] [--force] [--no-open]
import { execFileSync, spawn } from "node:child_process";
import { existsSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { homedir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const args = process.argv.slice(2);
const opt = (name, fallback) => {
  const i = args.indexOf(`--${name}`);
  return i >= 0 ? args[i + 1] : fallback;
};
const url = args.find((a) => /^https?:\/\//.test(a));
if (!url) {
  console.error("usage: walkthrough.mjs <url> [--voices female,male] [--voice female] [--out dir] [--force] [--no-open]");
  process.exit(2);
}
const step = (msg) => console.error(`[walkthrough] ${msg}`);
const home = (p) => p.replace(/^~/, homedir());

// Voices to narrate: the `active` entries of voices.json, or the ones --voices names, plus --voice,
// which is also the voice the page starts on (default: the first of them).
const registry = JSON.parse(readFileSync(join(HERE, "voices.json"), "utf8"));
const wanted = [...(opt("voices")?.split(",") || registry.voices.filter((v) => v.active).map((v) => v.id)), opt("voice")].filter(Boolean);
const unknown = wanted.filter((id) => !registry.voices.some((v) => v.id === id));
if (unknown.length || !wanted.length) {
  console.error(`unknown or no voices: ${unknown.join(", ")}; voices.json has ${registry.voices.map((v) => v.id).join(", ")}`);
  process.exit(2);
}
const initial = opt("voice", wanted[0]);
const requested = registry.voices.filter((v) => wanted.includes(v.id));

if (!existsSync(join(HERE, "node_modules"))) {
  execFileSync("npm", ["install", "--no-audit", "--no-fund", "--silent"], { cwd: HERE, stdio: "inherit" });
}

const u = new URL(url);
const slug = (u.pathname.replace(/\/+$/, "").split("/").pop() || u.hostname).replace(/[^a-z0-9-]+/gi, "-").slice(0, 80);
const out = join(opt("out") ? home(opt("out")) : join(homedir(), "Walkthroughs"), `${u.hostname.replace(/^www\./, "")}--${slug}`);
const index = join(out, "index.html");
const segmentsFile = join(out, "segments.json");
mkdirSync(out, { recursive: true });

const pageData = (title, voices) =>
  `<script id="wt-data" type="application/json">${JSON.stringify({
    title,
    url,
    initial,
    voices: voices.map(({ id, label }) => ({ id, label })),
  }).replace(/</g, "\\u003c")}</script>`;

// Pages from before voices.json (one audio.mp3) are rebuilt; their player cannot switch voices.
const fresh = args.includes("--force") || !existsSync(index) || !readFileSync(index, "utf8").includes('"voices":');
if (fresh) {
  // A rebuild starts clean: audio from an earlier capture would not match the new blocks.
  readdirSync(out).filter((f) => /^(audio.*\.mp3|voice-.*\.js)$/.test(f)).forEach((f) => rmSync(join(out, f)));

  // 1. Capture the rendered page as one self-contained file (styles, fonts, images inlined).
  const raw = join(out, "page.html");
  step("capturing page");
  execFileSync(join(HERE, "node_modules/.bin/single-file"), [url, raw, "--browser-wait-until-delay", "1500", "--filename-conflict-action", "overwrite"], { stdio: "inherit" });

  // 2. Tag narratable blocks and collect their text.
  step("extracting article");
  const { chromium } = await import("playwright-core");
  const browser = await chromium.launch({ channel: "chrome" });
  const page = await browser.newPage();
  const html = readFileSync(raw, "utf8").replace(/<meta[^>]+content-security-policy[^>]*>/gi, "");
  await page.setContent(html, { waitUntil: "domcontentloaded" });
  await page.addScriptTag({ path: join(HERE, "node_modules/@mozilla/readability/Readability.js") });
  await page.addScriptTag({ path: join(HERE, "extract.js") });
  const { title, segments } = await page.evaluate(() => window.__walkthroughExtract());
  const tagged = await page.evaluate(() => "<!DOCTYPE html>\n" + document.documentElement.outerHTML);
  await browser.close();
  rmSync(raw);
  if (!segments.length) throw new Error("no article text found");
  writeFileSync(segmentsFile, JSON.stringify(segments, null, 1));
  step(`${segments.length} blocks, ${segments.reduce((n, s) => n + s.text.split(/\s+/).length, 0)} words`);

  // 3. The page with its player; each voice's audio and cues arrive beside it as they finish.
  const player = `${pageData(title, requested)}\n<script>${readFileSync(join(HERE, "player.js"), "utf8")}</script>`;
  writeFileSync(index, tagged.replace(/<\/body>(?![\s\S]*<\/body>)/i, `${player}</body>`));
} else {
  // Cached: keep the page and its voices, add the requested ones it does not have yet.
  const html = readFileSync(index, "utf8");
  const voices = registry.voices.filter((v) => wanted.includes(v.id) || existsSync(join(out, `voice-${v.id}.js`)));
  const title = JSON.parse(html.match(/<script id="wt-data"[^>]*>([\s\S]*?)<\/script>/)[1]).title;
  writeFileSync(index, html.replace(/<script id="wt-data"[^>]*>[\s\S]*?<\/script>/, () => pageData(title, voices)));
}

// 4. Narrate the missing voices in parallel (Kokoro uses the CPU, Qwen the GPU); open the page on the first.
const missing = requested.filter((v) => fresh || !existsSync(join(out, `voice-${v.id}.js`)));
let opened = args.includes("--no-open");
const open = () => opened || ((opened = true), execFileSync("/usr/bin/open", ["-a", "Google Chrome", index]));
if (!missing.length) open();

const narrate = (v) =>
  new Promise((resolve, reject) => {
    const engine = registry.engines[v.engine];
    const python = process.env[engine.pythonEnv] || home(engine.python);
    const [pcm, cues] = [join(out, `${v.id}.pcm`), join(out, `${v.id}.cues.json`)];
    step(`narrating ${v.id} (${v.engine} ${v.voice})`);
    // Model libraries print to stdout; send the child's stdout to stderr so ours stays the result path.
    spawn(python, [join(HERE, "synth.py"), segmentsFile, pcm, cues, JSON.stringify(v)], { stdio: ["ignore", 2, 2] }).on("exit", (code) => {
      if (code !== 0) return reject(new Error(`${v.id}: narration failed`));
      execFileSync("ffmpeg", ["-y", "-loglevel", "error", "-f", "f32le", "-ar", "24000", "-ac", "1", "-i", pcm, "-b:a", "64k", join(out, `audio-${v.id}.mp3`)]);
      writeFileSync(join(out, `voice-${v.id}.js`), `__wtVoice(${JSON.stringify({ id: v.id, cues: JSON.parse(readFileSync(cues, "utf8")) })});\n`);
      rmSync(pcm);
      rmSync(cues);
      step(`${v.id} ready`);
      open();
      resolve();
    });
  });

const results = await Promise.allSettled(missing.map(narrate));
results.filter((r) => r.status === "rejected").forEach((r) => step(r.reason.message));
step(`done: ${index}`);
console.log(index);
process.exit(results.every((r) => r.status === "rejected") && results.length ? 1 : 0);
