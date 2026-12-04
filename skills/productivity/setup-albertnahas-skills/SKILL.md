---
name: setup-albertnahas-skills
description: "Set up this plugin once. Choose which hooks to switch on, pick core values, install the watch ticker, and turn off any older standalone copies of these tools."
disable-model-invocation: true
---

# Setup

Every hook in this plugin is off until the user chooses it. Walk through the steps in order, one question at a time, and say in one line what each choice does. Skip a step the user declines.

## 1. Hooks

Show the current values: `claude plugin configure albertnahas-skills@albertnahas --json`.

Ask which to switch on (multi-select):
- **git-freshness**: warns when the agent reads a git checkout that is behind origin, and blocks once when it is far behind. Costs a few milliseconds per tool call. Config: `~/.claude/git-freshness.json` (see `${CLAUDE_PLUGIN_ROOT}/hooks/git-freshness/README.md`).
- **datetime**: adds the current date and time to every prompt.
- **self-check**: when a prompt contains "self-check", a headless Haiku run checks the work against the request before the session may stop. Costs one Haiku call per checked turn.

Save the answer, keeping every value a string:

```bash
echo '{"git_freshness":"true","datetime":"false","self_check":"true"}' | claude plugin configure albertnahas-skills@albertnahas --values-stdin
```

The change applies to sessions started afterwards.

## 2. Core values

Ask whether the user wants standards injected at the start of every session and a short reminder on each prompt. If yes, tell them to run `/albertnahas-skills:core-values`, which offers templates and writes `~/.claude/core-values.yml`. Without that file the hook does nothing.

## 3. watch

Only on macOS with the Claude desktop app. Ask whether to install the ticker. If yes, check first that `~/Library/LaunchAgents/com.claude.watch.plist` does not already run another copy (if it does, ask before replacing it), then follow "Set up" in the `watch` skill: `install`, then `init` with the user's own Slack id.

## 4. leverage-lens

Ask whether to run `leverage-lens` after every task. If yes, add this line to `~/.claude/CLAUDE.md` (show it and get a yes before writing):

```markdown
At the end of every task, apply the `leverage-lens` skill: if the work hides a cheap, concrete leverage move, add one **Leverage:** line to the report; otherwise stay silent.
```

## 5. Older copies

Run `claude plugin list` and look for the standalone plugins this one replaces: `git-freshness`, `claude-core-values`, `session-managers`, `eval-loop`, `token-spend`. Also look in `~/.claude/settings.json` hooks for `inject-datetime.sh` or `self-check`. Both copies would fire. List what you found and, on a yes for each, disable it (`claude plugin disable <name>@<marketplace>`) or remove the settings entry.

## Done

Report in three lines: hooks on, what else was set up, what was left as it was.
