// Narration player injected into the captured page. Data: #wt-data {title, url, cues:[{id,start,end}]}.
(() => {
  const { url, cues } = JSON.parse(document.getElementById("wt-data").textContent);
  const store = `walkthrough:${url}`;
  const saved = JSON.parse(localStorage.getItem(store) || "{}");
  const audio = new Audio("audio.mp3");
  audio.preload = "auto";
  audio.playbackRate = saved.rate || 1;
  const blocks = cues.map((c) => document.querySelector(`[data-wt="${c.id}"]`));
  let current = -1;
  let follow = true;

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
        box-shadow:0 8px 30px rgba(0,0,0,.3); backdrop-filter:blur(8px); user-select:none; }
      button { all:unset; cursor:pointer; padding:6px 9px; border-radius:999px; font-size:14px; }
      button:hover { background:rgba(255,255,255,.12); }
      #back, #fwd { font-size:12px; font-variant-numeric:tabular-nums; }
      #speed { font-size:12px; font-variant-numeric:tabular-nums; min-width:30px; text-align:center; }
      #play { font-size:18px; width:22px; text-align:center; }
      #follow { font-size:12px; background:#ffc400; color:#000; display:none; }
      input { width:180px; accent-color:#ffc400; cursor:pointer; }
      .t { font-variant-numeric:tabular-nums; opacity:.8; min-width:86px; text-align:center; }
    </style>
    <div class="bar">
      <button id="prev" title="Previous paragraph (←)">⏮</button>
      <button id="back" title="Back 15 seconds (j)">↺15</button>
      <button id="play" title="Play / pause (space)">▶</button>
      <button id="fwd" title="Forward 15 seconds (l)">15↻</button>
      <button id="next" title="Next paragraph (→)">⏭</button>
      <input id="seek" type="range" min="0" max="1000" value="0" aria-label="Position">
      <span class="t" id="time">0:00 / 0:00</span>
      <button id="slower" title="Slower ([)">−</button>
      <button id="speed" title="Back to 1×">1×</button>
      <button id="faster" title="Faster (])">+</button>
      <button id="follow" title="Scroll back to the narration (f)">Follow</button>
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
    if (on === follow) return;
    follow = on;
    $("follow").style.display = on ? "none" : "";
    if (on) centre(current);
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
    audio.currentTime = t;
    highlight(indexAt(t));
    setFollow(true);
  };
  const jump = (i) => seek(cues[Math.max(0, Math.min(cues.length - 1, i))].start);
  const skip = (d) => seek(Math.max(0, Math.min(audio.duration, audio.currentTime + d)));

  const setRate = (r) => {
    r = Math.round(Math.max(0.5, Math.min(3, r)) * 10) / 10;
    audio.playbackRate = r;
    $("speed").textContent = `${r}×`;
    save();
  };
  const stepRate = (d) => setRate(audio.playbackRate + d);

  const save = () => localStorage.setItem(store, JSON.stringify({ t: audio.currentTime, rate: audio.playbackRate }));
  const toggle = () => (audio.paused ? audio.play() : audio.pause());

  audio.addEventListener("loadedmetadata", () => {
    if (saved.t) audio.currentTime = saved.t;
    $("time").textContent = `${fmt(audio.currentTime)} / ${fmt(audio.duration)}`;
    highlight(indexAt(audio.currentTime));
  });
  audio.addEventListener("timeupdate", () => {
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
  $("prev").onclick = () => jump(current >= 0 && audio.currentTime - cues[current].start > 2 ? current : current - 1);
  $("next").onclick = () => jump(current + 1);
  $("back").onclick = () => skip(-15);
  $("fwd").onclick = () => skip(15);
  $("slower").onclick = () => stepRate(-0.1);
  $("faster").onclick = () => stepRate(0.1);
  $("speed").onclick = () => setRate(1);
  $("follow").onclick = () => setFollow(true);
  $("seek").oninput = (e) => seek((e.target.value / 1000) * audio.duration);
  setRate(audio.playbackRate);

  // Reading ahead by hand stops the auto-scroll until Follow (or a jump) brings it back.
  for (const ev of ["wheel", "touchmove"]) addEventListener(ev, () => follow && setFollow(false), { passive: true });

  document.addEventListener("click", (e) => {
    const el = e.target.closest("[data-wt]");
    if (!el || e.target.closest("a") || getSelection().toString()) return;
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
      f: () => setFollow(true),
    };
    if (keys[e.key]) {
      e.preventDefault();
      keys[e.key]();
    }
  });
})();
