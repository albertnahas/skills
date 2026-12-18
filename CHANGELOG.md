# Changelog

## 0.2.10 (2026-12-18)

- New `intent-first-ticket` skill: tickets state the goal, outcome-level acceptance criteria, constraints and out of scope; investigation findings (paths, commands, code) go in a separate context section. Points to the team's autopilot guidance skill when one is installed.

## 0.2.9 (2026-12-17)

- `article-walkthrough`: voices come from `voices.json` (id, label, engine, voice, model, active), so a new voice is one entry. The female Kokoro voice is the default; the male Qwen3-TTS voice is narrated on request (`--voice male`), in parallel, and added to an existing page without a rebuild. The player switches voices at the same spot (`v`), and ◎ always scrolls back to the narration (`f`).

## 0.2.8 (2026-12-16)

- `article-walkthrough`: second voice. Each article gets a coin toss between Kokoro `af_heart` (female) and Qwen3-TTS `aiden` (male, on Apple Silicon via mlx-audio); `--voice` picks one. A bare link is no longer a trigger: the skill runs only when a walkthrough is asked for.
- `article-walkthrough`: speed is now `−` and `+` beside the rate, 0.1 per step from 0.5× to 3× (also `[` and `]`); clicking the rate resets it to 1×.

## 0.2.7 (2026-12-16)

- `article-walkthrough`: back and forward 15-second buttons beside play, also on `j` and `l`.

## 0.2.6 (2026-12-16)

- `article-walkthrough`: auto-scroll always lands on the narrated paragraph. A jump scrolls once, to the new paragraph, retargeting any scroll still in flight; far jumps land instantly.

## 0.2.5 (2026-12-16)

- `article-walkthrough`: new skill. An article URL becomes the same page, narrated locally by Kokoro, with the current paragraph highlighted, auto-scroll, previous/next paragraph, speed and click-to-jump. One command, no model tokens per article.

## 0.2.4 (2026-12-11)

- `session-managers`: a relayed status is dated from its session's last turn, so a relative deadline in it ("tonight") is checked against today before it's passed on; managers write absolute dates.

## 0.2.3 (2026-12-08)

- `archive-finished`: new skill. From any desktop session, it checks every open session, archives the finished ones, asks the unclear ones whether they're done, and leaves the rest with a reason. Running it is your agreement to archive what it confirms finished.
- `leverage-lens`: upstream-work and consumer-token patterns.

## 0.2.2 (2026-12-04)

- `watch`: `pause <id>` and `resume <id>`. A paused source keeps its threads and cursor and costs nothing per tick; `resume` skips what came in while paused unless `--catch-up`. `list` shows PAUSED.

## 0.2.1 (2026-12-04)

- `watch`: a delivered message carries at most 10 earlier undelivered items, and the rest stay in the inbox; `--exclude-channels`; `events.log` and `ticks.jsonl` keep 7 days and at most 2 MB; SKILL.md rewritten for the current design.
- `mentions-drafts`: find the voice skill by its listed name, since plugin skills do not resolve by bare name.

## 0.2.0 (2026-12-04)

- `watch`: the full engine, now developed here. Slack sources (channels, mentions of a user or team anywhere, DMs) with one-session routing by priority, `init` and `install` subcommands, `read-file` for attachments, and an inbox delivered on resume by a SessionStart hook. `install` runs a stable copy in `~/.claude/watch/bin`, so plugin updates do not break the job.
- `mentions-drafts`: reply drafts for every mention and DM, in a session whose settings deny every send tool.

## 0.1.1 (2026-12-04)

- `setup-albertnahas-skills`: quote its description, so strict YAML parsers and `npx skills` see it.
- self-check README: describe the plugin wiring and its known limits.
- READMEs for `eval-rubric` and `setup-albertnahas-skills`.

## 0.1.0 (2026-12-04)

First public release, one plugin for the whole setup.

- Skills: `watch`, `find-session`, `token-spend`, `skill-cost`, `senior-manager`, `section-manager`, `fresh-eye`, `mob-review`, `eval-rubric`, `leverage-lens`, `oss-launch`, `catch-up`, `ask-albert`, `setup-albertnahas-skills`.
- Commands: `/core-values`, `/eval-loop`.
- Hooks: `git-freshness`, `self-check` and `datetime` (off until switched on in setup), `core-values`, `eval-loop` and the senior-manager context module.
- Merged in from their own repos: git-freshness 1.1, claude-core-values, claude-session-managers, eval-loop, claude-token-spend.
