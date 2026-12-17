---
name: article-walkthrough
argument-hint: "<article-url> [--voice male] [--force]"
description: >
  Turn any article URL into a narrated walkthrough: the page in its exact original style,
  read aloud locally (free; a female voice by default, a male one on request), with the current
  paragraph highlighted and the page auto-scrolling along. Switch voices without losing your place; play/pause, previous/next paragraph, speed, click-to-jump. One
  deterministic command, zero model tokens per article. Use only when the user asks for it:
  "walkthrough this", "read this to me", "narrate this article", "audio walkthrough",
  "make this a walkthrough". A bare article link means summarize, not this.
---

# Article walkthrough

Run the script with the URL and nothing else. Do not read, summarize or rewrite the article:
the script does all the work, so the cost stays at one tool call.

```bash
node "<SKILL_DIR>/walkthrough.mjs" "<url>"
```

`<SKILL_DIR>` is this skill's absolute directory. Run it in the background. It narrates the
active voices (the female one, Kokoro: about 3 minutes for a 15-minute article) and opens the page
in Google Chrome. Requested extra voices run in parallel and appear in the player when they finish
(the male one, Qwen3-TTS: about 9 minutes), without a reload. Reply with one line: the path, and the keys below.

- Output: `~/Walkthroughs/<site>--<slug>/`: `index.html`, plus `audio-<voice>.mp3` and
  `voice-<voice>.js` per voice. Re-running a URL opens the cached page and narrates only voices
  it lacks; `--force` rebuilds it.
- `--voice male` when the user asks for the male voice: it is narrated too and the page starts
  on it. Asking again for a page that already exists only adds the missing voice.
  `--voices female,male` names the exact set.
- `--out <dir>` changes the output root; `--no-open` skips opening Chrome.
- In the page: space play/pause, ← → previous/next paragraph, `j` `l` 15 seconds, `[` `]`
  speed, `v` or the voice buttons switch voice at the same spot, `f` or ◎ scrolls back to the
  narration. Click any paragraph to jump there. Position, speed and voice are remembered per
  article.

## Voices

`voices.json` is the list. Each voice has an `id` (also its button and file name), a `label`,
an `engine`, the engine's `voice` name (and `model` where the engine needs one) and `active`.
Active voices are narrated for every article; inactive ones only on request. To add a voice of an existing engine, add an
entry. A new model family also needs an `engines` entry (its Python interpreter) and one
generator function in `synth.py`'s `ENGINES`.

## How it works

1. `single-file-cli` renders the page in headless Chrome and saves it as one self-contained
   file (styles, fonts, images inlined, scripts dropped), so it looks exactly like the site.
2. `extract.js` runs Mozilla Readability to decide what the article is, then tags the
   original blocks (headings, paragraphs, list items, quotes) with `data-wt` ids and takes
   their visible text. Consent banners are removed.
3. `synth.py` narrates each block once per voice: Kokoro in parallel CPU worker processes,
   Qwen3-TTS on the GPU through MLX, one paragraph per call. Cue times come from exact sample
   counts, so the highlight never drifts, and switching voices maps the same paragraph and
   the same fraction of it.
4. `player.js` is injected: one `<audio>` element, speed via `playbackRate`, a control bar
   in a shadow root so the site's CSS can't touch it.

## Requirements

Node 20+, ffmpeg, Google Chrome, and:

- Kokoro (the female voice): the Python venv and models that `npx hyperframes tts` installs
  (`~/.cache/hyperframes/venv`, `~/.cache/hyperframes/tts`). Override with `HYPERFRAMES_PYTHON`
  and `KOKORO_DIR`.
- Qwen3-TTS (the male voice, Apple Silicon): `uv venv -p 3.12 ~/.cache/mlx-audio-venv && VIRTUAL_ENV=~/.cache/mlx-audio-venv uv pip install mlx-audio`.
  The 3 GB model downloads on first use. Override with `MLX_AUDIO_PYTHON`.

Node deps install on first run.

## When it fails

- `no article text found`: the page is behind a login or paywall, or Readability found no
  article. Say so; don't work around a paywall.
- Some blocks missing or extra in the narration: check `segments.json` next to the output.
