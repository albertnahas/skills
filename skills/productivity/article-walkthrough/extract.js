// Runs inside the captured page. Tags each narratable block with data-wt="<i>" and returns its spoken text.
// Readability decides what the article is; the original DOM keeps its look, so highlight and audio stay in sync.
window.__walkthroughExtract = () => {
  const norm = (s) => s.replace(/\(opens in a new (window|tab)\)/gi, "").replace(/\s+/g, " ").trim();
  const BLOCKS = "h1,h2,h3,h4,h5,h6,p,li,blockquote,figcaption,dt,dd";
  const SKIP = "nav,header:not(article header),footer,aside,button,form,pre,code,svg,[role=navigation],[aria-hidden=true]";

  document.querySelectorAll("script,noscript").forEach((s) => s.remove());
  // Consent banners and modals were frozen into the capture; nothing can dismiss them now.
  for (const el of document.body.querySelectorAll("*")) {
    const { position } = getComputedStyle(el);
    if ((position === "fixed" || position === "sticky") && /cookie|consent|gdpr/i.test(el.textContent + el.id + el.className)) el.remove();
  }
  const article = new Readability(document.cloneNode(true), { keepClasses: false }).parse();
  if (!article) return { title: document.title, segments: [] };

  const box = document.createElement("div");
  box.innerHTML = article.content;
  const keep = new Set([article.title, article.excerpt].filter(Boolean).map(norm));
  box.querySelectorAll(BLOCKS).forEach((el) => keep.add(norm(el.textContent)));
  const body = norm(box.textContent);
  const inArticle = (t) => keep.has(t) || (t.split(" ").length >= 4 && body.includes(t));

  // Visible text only: drops screen-reader-only spans and hidden duplicates.
  const spoken = (el) => {
    let out = "";
    const walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    for (let n = walk.nextNode(); n; n = walk.nextNode()) {
      const p = n.parentElement;
      const r = p.getBoundingClientRect();
      if (p.closest("[aria-hidden=true]") || r.width <= 1 || r.height <= 1 || !p.checkVisibility()) continue;
      out += n.data;
    }
    return norm(out);
  };

  // Prose written as bare text split by <br> (no <p>): wrap each run in a span so it can be narrated.
  for (const el of [...document.body.querySelectorAll("*")]) {
    if (el.closest(BLOCKS) || el.closest(SKIP) || !el.querySelector(":scope > br")) continue;
    const own = [...el.childNodes].filter((n) => n.nodeType === 3).map((n) => n.data).join(" ");
    if (norm(own).split(" ").length < 12) continue;
    let run = [];
    const flush = () => {
      if (norm(run.map((n) => n.textContent).join("")).length) {
        const span = document.createElement("span");
        span.className = "wt-run";
        run[0].before(span);
        span.append(...run);
      }
      run = [];
    };
    for (const n of [...el.childNodes]) {
      const blockish = n.nodeType === 1 && (n.tagName === "BR" || getComputedStyle(n).display !== "inline");
      blockish ? flush() : run.push(n);
    }
    flush();
  }

  // A table-of-contents entry is a list item that is just one in-page link.
  const isToc = (el) => el.tagName === "LI" && norm(el.querySelector('a[href^="#"]')?.textContent ?? "") === norm(el.textContent);
  const picked = [...document.body.querySelectorAll(`${BLOCKS},span.wt-run`)].filter(
    (el) => !el.closest(SKIP) && el.checkVisibility() && !isToc(el) && inArticle(norm(el.textContent)),
  );
  const leaves = picked.filter((el) => !picked.some((o) => o !== el && el.contains(o)));

  const segments = [];
  // Back matter (references, footnotes) is for looking up, not listening to: narration ends there.
  const END = /^(references|bibliography|works cited|citations|(data )?sources|footnotes|endnotes|notes)$/i;
  for (const el of leaves) {
    const text = spoken(el).replace(/https?:\/\/\S+/g, "").trim();
    if (/^H\d$/.test(el.tagName) && END.test(text)) break;
    if (!/[a-z0-9]/i.test(text) || text === segments.at(-1)?.text) continue;
    el.dataset.wt = segments.length;
    segments.push({ id: segments.length, kind: /^H\d$/.test(el.tagName) ? "heading" : "text", text });
  }
  return { title: article.title || document.title, segments };
};
