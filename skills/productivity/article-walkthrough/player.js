// Narration player injected into the captured page.
// Data: #wt-data {title, url, initial, voices:[{id,label}]}. Each voice ships as audio-<id>.mp3 plus
// voice-<id>.js, which calls window.__wtVoice({id, cues:[{id,start,end}]}) once that voice is narrated.
(() => {
  const { url, initial, voices } = JSON.parse(document.getElementById("wt-data").textContent);
  const store = `walkthrough:${url}`;
  const saved = JSON.parse(localStorage.getItem(store) || "{}");
  const ready = {}; // voice id -> cues
  const audio = new Audio();
  audio.preload = "auto";
  let voice = null; // active voice id
  let cues = [];
  let blocks = [];
  let current = -1;
  let follow = true;
  let resume = null; // {t, play} applied once the next source has loaded

  const page = document.createElement("style");
  page.textContent = `
    [data-wt] { cursor: pointer; border-radius: 4px; transition: background-color .25s, box-shadow .25s; -webkit-box-decoration-break: clone; box-decoration-break: clone; }
    [data-wt]:hover { background-color: rgba(255, 196, 0, .08) !important; }
    [data-wt].wt-on { background-color: rgba(255, 196, 0, .22) !important; box-shadow: 0 0 0 6px rgba(255, 196, 0, .22) !important; }
    .wt-run.wt-on { box-shadow: none !important; }
    body { padding-bottom: 96px !important; }`;
  document.head.append(page);

  const host = document.createElement("div");
  host.style.cssText = "position:fixed;left:50%;bottom:20px;transform:translateX(-50%);z-index:2147483647";
  const ui = host.attachShadow({ mode: "open" });
  ui.innerHTML = `
    <style>
      .bar { display:flex; align-items:center; gap:6px; padding:8px 12px; border-radius:999px;
        background:rgba(20,20,22,.92); color:#fff; font:13px/1 -apple-system,system-ui,sans-serif;
        box-shadow:0 8px 30px rgba(0,0,0,.3); backdrop-filter:blur(8px); user-select:none; white-space:nowrap; }
      button { all:unset; cursor:pointer; padding:6px 9px; border-radius:999px; font-size:14px; }
      button:hover { background:rgba(255,255,255,.12); }
      button:disabled { opacity:.35; cursor:default; background:none; }
      #back, #fwd, #speed, .voice { font-size:12px; font-variant-numeric:tabular-nums; }
      #speed { min-width:30px; text-align:center; }
      #play { font-size:18px; width:22px; text-align:center; }
      #follow.off { background:#ffc400; color:#000; }
      .voices { display:flex; border-radius:999px; background:rgba(255,255,255,.08); }
      .voice.on { background:#ffc400; color:#000; }
      input { width:160px; accent-color:#ffc400; cursor:pointer; }
      .t { font-variant-numeric:tabular-nums; opacity:.8; min-width:86px; text-align:center; }
    </style>
    <div class="bar">
      <button id="prev" title="Previous paragraph (←)">⏮</button>
      <button id="back" title="Back 15 seconds (j)">↺15</button>
      <button id="play" title="Play / pause (space)">▶</button>
      <button id="fwd" title="Forward 15 seconds (l)">15↻</button>
      <button id="next" title="Next paragraph (→)">⏭</button>
      <input id="seek" type="range" min="0" max="1000" value="0" aria-label="Position">
      <span class="t" id="time">preparing…</span>
      <button id="slower" title="Slower ([)">−</button>
      <button id="speed" title="Back to 1×">1×</button>
      <button id="faster" title="Faster (])">+</button>
      <span class="voices">${voices.map((v) => `<button class="voice" data-v="${v.id}" disabled title="${v.label} voice (v): still narrating">${v.label}</button>`).join("")}</span>
      <button id="follow" title="Scroll to the narration (f)">◎</button>
    </div>`;
  document.body.append(host);
  const $ = (id) => ui.getElementById(id);
  const fmt = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

  const indexAt = (t) => {
    let lo = 0, hi = cues.length - 1;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      cues[mid].start <= t ? (lo = mid) : (hi = mid - 1);
    }
    return lo;
  };

  // One absolute target per change: a new call retargets any scroll still in flight instead of
  // measuring from a viewport that has not moved yet. Far jumps land instantly rather than racing past the page.
  const centre = (i) => {
    const r = blocks[i]?.getBoundingClientRect();
    if (!r) return;
    const top = scrollY + r.top - Math.max(80, (innerHeight - r.height) / 2);
    scrollTo({ top, behavior: Math.abs(top - scrollY) > innerHeight ? "instant" : "smooth" });
  };

  const setFollow = (on) => {
    $("follow").classList.toggle("off", !on);
    if (on && !follow) centre(current);
    follow = on;
  };

  const highlight = (i) => {
    if (i === current) return;
    blocks[current]?.classList.remove("wt-on");
    current = i;
    blocks[i]?.classList.add("wt-on");
    if (follow) centre(i);
  };

  // Highlight first, then follow: exactly one scroll per jump, always to the new paragraph.
  const seek = (t) => {
    if (!voice) return;
    audio.currentTime = t;
    highlight(indexAt(t));
    setFollow(true);
  };
  const jump = (i) => seek(cues[Math.max(0, Math.min(cues.length - 1, i))].start);
  const skip = (d) => seek(Math.max(0, Math.min(audio.duration, audio.currentTime + d)));

  const save = () => voice && localStorage.setItem(store, JSON.stringify({ t: audio.currentTime, rate: audio.playbackRate, voice }));

  const setRate = (r) => {
    r = Math.round(Math.max(0.5, Math.min(3, r)) * 10) / 10;
    audio.defaultPlaybackRate = audio.playbackRate = r; // the default survives a source change
    $("speed").textContent = `${r}×`;
    save();
  };
  const stepRate = (d) => setRate(audio.playbackRate + d);
  const toggle = () => voice && (audio.paused ? audio.play() : audio.pause());

  // Switching voices keeps the place: same paragraph, same fraction of the way through it.
  const use = (id) => {
    if (id === voice || !ready[id] || resume) return;
    let t = saved.voice === id ? saved.t || 0 : 0;
    if (voice) {
      const c = cues[current];
      const n = ready[id][current];
      const frac = Math.max(0, Math.min(1, (audio.currentTime - c.start) / (c.end - c.start)));
      t = n.start + frac * (n.end - n.start);
    }
    resume = { t, play: voice !== null && !audio.paused };
    voice = id;
    cues = ready[id];
    blocks = cues.map((c) => document.querySelector(`[data-wt="${c.id}"]`));
    audio.src = `audio-${id}.mp3`;
    ui.querySelectorAll(".voice").forEach((b) => b.classList.toggle("on", b.dataset.v === id));
  };

  window.__wtVoice = ({ id, cues: c }) => {
    ready[id] = c;
    const b = ui.querySelector(`.voice[data-v="${id}"]`);
    b.disabled = false;
    b.title = `${b.textContent} voice (v)`;
    const preferred = saved.voice || initial;
    if (!voice || (id === preferred && audio.paused && !audio.currentTime)) use(id);
  };

  // A voice still narrating has no file yet: retry until it lands, so it appears without a reload.
  const load = (id) => {
    const s = document.createElement("script");
    s.src = `voice-${id}.js?${Date.now()}`;
    s.onload = () => s.remove();
    s.onerror = () => (s.remove(), setTimeout(() => load(id), 15000));
    document.head.append(s);
  };
  voices.forEach((v) => load(v.id));

  audio.addEventListener("loadedmetadata", () => {
    audio.currentTime = resume?.t || 0;
    if (resume?.play) audio.play();
    resume = null;
    current = -1;
    highlight(indexAt(audio.currentTime));
    $("time").textContent = `${fmt(audio.currentTime)} / ${fmt(audio.duration)}`;
    save();
  });
  audio.addEventListener("timeupdate", () => {
    if (resume) return;
    highlight(indexAt(audio.currentTime));
    $("seek").value = (audio.currentTime / audio.duration) * 1000 || 0;
    $("time").textContent = `${fmt(audio.currentTime)} / ${fmt(audio.duration || 0)}`;
  });
  audio.addEventListener("play", () => ($("play").textContent = "⏸"));
  audio.addEventListener("pause", () => {
    $("play").textContent = "▶";
    save();
  });
  setInterval(() => audio.paused || save(), 5000);

  $("play").onclick = toggle;
  $("prev").onclick = () => voice && jump(audio.currentTime - cues[current].start > 2 ? current : current - 1);
  $("next").onclick = () => voice && jump(current + 1);
  $("back").onclick = () => skip(-15);
  $("fwd").onclick = () => skip(15);
  $("slower").onclick = () => stepRate(-0.1);
  $("faster").onclick = () => stepRate(0.1);
  $("speed").onclick = () => setRate(1);
  $("follow").onclick = () => {
    follow = false;
    setFollow(true);
  };
  $("seek").oninput = (e) => seek((e.target.value / 1000) * audio.duration);
  ui.querySelectorAll(".voice").forEach((b) => (b.onclick = () => use(b.dataset.v)));
  setRate(saved.rate || 1);

  // Reading ahead by hand stops the auto-scroll until ◎ (or a jump) brings it back.
  for (const ev of ["wheel", "touchmove"]) addEventListener(ev, () => follow && setFollow(false), { passive: true });

  document.addEventListener("click", (e) => {
    const el = e.target.closest("[data-wt]");
    if (!voice || !el || e.target.closest("a") || getSelection().toString()) return;
    jump(blocks.indexOf(el));
    audio.play();
  });

  document.addEventListener("keydown", (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey || e.target.matches?.("input,textarea,[contenteditable]")) return;
    const keys = {
      " ": toggle,
      k: toggle,
      ArrowLeft: () => $("prev").click(),
      ArrowRight: () => $("next").click(),
      j: () => skip(-15),
      l: () => skip(15),
      "[": () => stepRate(-0.1),
      "]": () => stepRate(0.1),
      f: () => $("follow").click(),
      v: () => use(voices.map((v) => v.id).find((id) => id !== voice && ready[id])),
    };
    if (keys[e.key]) {
      e.preventDefault();
      keys[e.key]();
    }
  });
})();
