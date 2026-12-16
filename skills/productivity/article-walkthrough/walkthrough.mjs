#!/usr/bin/env node
// Article URL -> the page in its own style, narrated by Kokoro, with synced highlight and auto-scroll.
// Usage: walkthrough.mjs <url> [--voice af_heart|aiden] [--out ~/Walkthroughs] [--force] [--no-open]
// Voice: Kokoro af_heart (female) or Qwen3-TTS Aiden (male), a coin toss unless --voice picks one.
import { execFileSync, spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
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
  console.error("usage: walkthrough.mjs <url> [--voice af_heart|aiden] [--out dir] [--force] [--no-open]");
  process.exit(2);
}
const voice = opt("voice", Math.random() < 0.5 ? "af_heart" : "aiden").toLowerCase();
const root = opt("out", join(homedir(), "Walkthroughs")).replace(/^~/, homedir());
const python =
  voice === "aiden"
    ? process.env.MLX_AUDIO_PYTHON || join(homedir(), ".cache/mlx-audio-venv/bin/python")
    : process.env.HYPERFRAMES_PYTHON || join(homedir(), ".cache/hyperframes/venv/bin/python");

if (!existsSync(join(HERE, "node_modules"))) {
  execFileSync("npm", ["install", "--no-audit", "--no-fund", "--silent"], { cwd: HERE, stdio: "inherit" });
}

const u = new URL(url);
const slug = (u.pathname.replace(/\/+$/, "").split("/").pop() || u.hostname).replace(/[^a-z0-9-]+/gi, "-").slice(0, 80);
const out = join(root, `${u.hostname.replace(/^www\./, "")}--${slug}`);
const index = join(out, "index.html");
mkdirSync(out, { recursive: true });

const step = (msg) => console.error(`[walkthrough] ${msg}`);

if (existsSync(index) && !args.includes("--force")) {
  step(`cached: ${index}`);
} else {
  // 1. Capture the rendered page as one self-contained file (styles, fonts, images inlined).
  const raw = join(out, "page.html");
  step("capturing page");
  execFileSync(join(HERE, "node_modules/.bin/single-file"), [url, raw, "--browser-wait-until-delay", "1500"], { stdio: "inherit" });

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
  if (!segments.length) throw new Error("no article text found");
  writeFileSync(join(out, "segments.json"), JSON.stringify(segments, null, 1));
  step(`${segments.length} blocks, ${segments.reduce((n, s) => n + s.text.split(/\s+/).length, 0)} words`);

  // 3. Narrate every block; cues come from exact sample counts.
  step(`narrating with ${voice === "aiden" ? "Qwen3-TTS" : "Kokoro"} (${voice})`);
  const synth = spawnSync(python, [join(HERE, "synth.py"), join(out, "segments.json"), join(out, "audio.pcm"), join(out, "cues.json"), voice], {
    stdio: ["ignore", 2, "inherit"], // model libraries print to stdout; keep ours for the result path
  });
  if (synth.status !== 0) throw new Error("synthesis failed");
  const cues = JSON.parse(readFileSync(join(out, "cues.json"), "utf8"));
  execFileSync("ffmpeg", ["-y", "-loglevel", "error", "-f", "f32le", "-ar", "24000", "-ac", "1", "-i", join(out, "audio.pcm"), "-b:a", "64k", join(out, "audio.mp3")]);

  // 4. Inject the player.
  const player =
    `<script id="wt-data" type="application/json">${JSON.stringify({ title, url, cues }).replace(/</g, "\\u003c")}</script>\n` +
    `<script>${readFileSync(join(HERE, "player.js"), "utf8")}</script>`;
  writeFileSync(index, tagged.replace(/<\/body>(?![\s\S]*<\/body>)/i, `${player}</body>`));
  execFileSync("rm", ["-f", raw, join(out, "audio.pcm"), join(out, "cues.json")]);
  step(`done: ${index}`);
}

if (!args.includes("--no-open")) execFileSync("/usr/bin/open", ["-a", "Google Chrome", index]);
console.log(index);
