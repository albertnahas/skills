---
name: oss-launch
description: 'Takes a local tool (hook, script, CLI, skill, plugin) to a public, discoverable open-source release: proves it works and earns its cost with real usage data and benchmarks, packages it (Claude Code plugin + marketplace when it fits), publishes the GitHub repo with topics, badges, CI and a release, then lists it where people look. Use when the user says "open-source this", "publish it", "make it a plugin", "launch", "promote it", or asks whether a local tool is worth open-sourcing.'
---

# OSS Launch

Stars come from a tool that fixes one dull, repeated pain with one command and a result you can see, plus proof. Do every phase, and lead the final report with what failed.

## 0. Should it ship?

Pick from what the user already runs privately (`~/.claude/hooks`, `~/.claude/skills`, local repos). Ship it only if a stranger can install it in one command and it is not tied to an employer or a personal setup. Never publish company code, internal names, URLs, ids, paths, secrets or personal data. Sanitize in a staging copy and scan before the first commit, so history never holds the raw version.

## 1. Prove it with data before claiming anything

- **Effectiveness from real usage.** Replay real tool calls from `~/.claude/projects/**/*.jsonl` (recursive: subagent transcripts are nested) through old and new versions. Print aggregates only, never paths or commands. Ask "what share of the cases it should catch does it actually see?" A hook watching file-read tools can turn out to see a small share of reads, because agents also read through Bash.
- **Did it work when it fired?** Find each real trigger in transcripts and check the next tool calls: did the agent act on it?
- **Cost.** Benchmark per-call latency against a no-op floor (`cat >/dev/null`), 300 runs, median and p95, on stock macOS bash 3.2. Then confirm inside real Claude Code: `claude -p --model haiku --plugin-dir <dir> --debug-file <log>` and read the hook durations. Hooks matching the same event run in parallel, so compare against the user's existing hooks (`jq '.hooks' ~/.claude/settings.json`).
- **Hot-path rule for hooks:** every spawned process costs 5-10 ms on every call. Read stdin with jq directly (no `cat`), take the clock from jq `now` (bash 3.2 has no `$EPOCHSECONDS`), find the repo or config in pure bash, never `$(...)` inside loops. A handler-level `if` filter only helps when the matching commands are rare; measure the command mix first.
- Write a regression test for every bug found, and show it fails without the fix.
- Every README number must come from a run you can point to.

## 2. Package

Claude Code plugin + single-plugin marketplace in one repo:
- `.claude-plugin/plugin.json` (name, version, description, author, homepage, repository, license, keywords) and `.claude-plugin/marketplace.json` (name, description, owner, plugins[{name, source: "./"}]).
- `hooks/hooks.json` with `"${CLAUDE_PLUGIN_ROOT}/..."` and a `timeout` in seconds. Persistent data: `${CLAUDE_PLUGIN_DATA}`. Config the user edits lives outside the plugin dir (updates overwrite it).
- Portability traps: no `timeout` on stock macOS (use it only if present), GNU `stat -c` before BSD `stat -f`, background `git fetch` with `GIT_TERMINAL_PROMPT=0` and SSH `BatchMode=yes`.
- `tests/run.sh` end to end on real fixtures; CI matrix `ubuntu-latest` + `macos-latest`; `bench/` scripts so readers can reproduce the numbers.
- Validate: `claude plugin validate . --strict`.

## 3. README that sells (single source for every post)

Order: one-line promise, the pain in two sentences, behaviour table, install (2 lines), what it looks like, **the data** (before/after table), **cost** (benchmark table plus an honest trade-off paragraph), configure, how it works, reproduce. Badges: CI, "Claude Code plugin", license.

## 4. Publish

- `gh repo create <owner>/<name> --public --source . --push --description "<keyword-rich>" --homepage "<repo>#install"`.
- Topics (up to 20): claude-code, claude-code-plugin, claude-code-hooks, claude-code-marketplace, claude-code-mod, claude-plugin, claude, anthropic, ai-agents, coding-agents, agentic-coding, developer-tools, llm, plus domain words.
- `git tag vX.Y.Z`, push tags, `gh release create` with install steps and the headline numbers. Wait for CI to go green.
- Verify a stranger's install: `claude plugin marketplace add <owner>/<name>` under a temporary `CLAUDE_CONFIG_DIR`, then validate the cached copy.

## 5. Promote

Every post is outward-facing: get the user's yes before posting anywhere. Lead each post with the surprising data point, not the feature list.

| Channel | How |
|---|---|
| X, LinkedIn, Bluesky | The user's own account; draft the post, let them send it or confirm |
| composio-community/awesome-claude-plugins | PR adding one line "Add <name> to <Section>" |
| karanb192/awesome-claude-code-mods | Automatic, needs the topic `claude-code-mod` |
| quemsah/awesome-claude-plugins | Auto-crawled |
| hesreallyhim/awesome-claude-code | Repo at least 14 days old with later commits and 100+ stars; **human-only web form**, agent or CLI submissions risk a ban. Hand it to the user with the date it becomes eligible |
| Show HN | Needs an established account |

## 6. Report

Lead with what failed or was refused. Then: repo and release link, headline numbers, where it was posted (links), and what is waiting on the user (and when).
