---
name: article-walkthrough
argument-hint: "<article-url> [--voice af_heart] [--force]"
description: >
  Turn any article URL into a narrated walkthrough: the page in its exact original style,
  read aloud by Kokoro (local, free), with the current paragraph highlighted and the page
  auto-scrolling along. Play/pause, previous/next paragraph, speed, click-to-jump. One
  deterministic command, zero model tokens per article. Use when the user drops an article
  or blog link and wants to listen to it, says "walkthrough this", "read this to me",
  "narrate this article", "audio walkthrough", or "make this a walkthrough".
---

# Article walkthrough

Run the script with the URL and nothing else. Do not read, summarize or rewrite the article:
the script does all the work, so the cost stays at one tool call.

```bash
node "<SKILL_DIR>/walkthrough.mjs" "<url>"
```

`<SKILL_DIR>` is this skill's absolute directory. Run it in the background (a 15-minute
article takes about 2 minutes); it opens the result in Google Chrome when done and prints
the path. Reply with one line: the path, and the keys below.

- Output: `~/Walkthroughs/<site>--<slug>/index.html` + `audio.mp3`. Re-running a URL opens
  the cached copy; `--force` rebuilds it.
- `--voice`: any Kokoro English voice (`af_heart` default, `am_michael`, `bf_emma`, `bm_george`, ...).
- `--out <dir>` changes the output root; `--no-open` skips opening Chrome.
- Keys in the page: space play/pause, ← → previous/next paragraph, `[` `]` speed, `f`
  resume auto-scroll after scrolling by hand. Click any paragraph to jump there. Position
  and speed are remembered per article.

## How it works

1. `single-file-cli` renders the page in headless Chrome and saves it as one self-contained
   file (styles, fonts, images inlined, scripts dropped), so it looks exactly like the site.
2. `extract.js` runs Mozilla Readability to decide what the article is, then tags the
   original blocks (headings, paragraphs, list items, quotes) with `data-wt` ids and takes
   their visible text. Consent banners are removed.
3. `synth.py` narrates each block with Kokoro in parallel worker processes; cue times come
   from exact sample counts, so the highlight never drifts.
4. `player.js` is injected: one `<audio>` element, speed via `playbackRate`, a control bar
   in a shadow root so the site's CSS can't touch it.

## Requirements

Node 20+, ffmpeg, Google Chrome, and Kokoro: the Python venv and models that
`npx hyperframes tts` installs (`~/.cache/hyperframes/venv`, `~/.cache/hyperframes/tts`).
Override with `HYPERFRAMES_PYTHON` and `KOKORO_DIR`. Node deps install on first run.

## When it fails

- `no article text found`: the page is behind a login or paywall, or Readability found no
  article. Say so; don't work around a paywall.
- Some blocks missing from narration: text sits in bare `<div>`/`<br>` markup instead of
  paragraphs. Check `segments.json` next to the output.
