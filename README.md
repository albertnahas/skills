# Skills

My Claude Code setup in one plugin: the skills and hooks I use every day to run agents, review code and ship work, with the private bits taken out.

Each one fixes a pain I kept hitting: a session burning tokens to poll a PR, an agent confidently reading a checkout 800 commits old, a past session I could not find, a diagnosis nobody double-checked, a good tool that stayed on my laptop. They are small and plain Markdown or shell, so read them, change them, make them yours.

## Install

**Claude Code plugin** (updates itself):

```bash
claude plugin marketplace add albertnahas/skills
claude plugin install albertnahas-skills@albertnahas
```

Or inside Claude Code: `/plugin marketplace add albertnahas/skills`, then `/plugin install albertnahas-skills@albertnahas`.

Then run **`/albertnahas-skills:setup-albertnahas-skills`** once. Every hook is off until you switch it on there.

**Editable copies of the skills only** (via [skills.sh](https://skills.sh); no hooks, and the skills are written for Claude Code):

```bash
npx skills@latest add albertnahas/skills
```

Pick one: installing both gives you every skill twice. Run `/ask-albert` when you are not sure which one fits.

## Skills

**User-invoked** skills run only when you type them. **Model-invoked** skills can also be picked up by the agent when the task fits.

### Agent ops

Running Claude Code sessions well: what they wait on, what they cost, how to get back to them.

- **[watch](./skills/agent-ops/watch/)** (model-invoked): Watch Slack channels, mentions of you or your team anywhere, DMs, threads, GitHub PRs and Jira tickets from outside the session, and wake each session only when something it cares about changes. A quiet check adds nothing to any session's context. macOS and the Claude desktop app.
- **[mentions-drafts](./skills/agent-ops/mentions-drafts/)** (model-invoked): Every Slack mention and DM becomes a reply draft in your voice, in the right thread. You send it; the session is not allowed to.
- **[find-session](./skills/agent-ops/find-session/)** (model-invoked): Find a past Claude Code session by topic and get the exact command to resume it. Indexing and ranking run locally; only the final pick uses the model.
- **[token-spend](./skills/agent-ops/token-spend/)** (model-invoked): What is eating your Claude Code tokens and cost: your local transcripts, deduped and priced, as one HTML report.
- **[skill-cost](./skills/agent-ops/skill-cost/)** (model-invoked): Measure what a skill costs to run: headless runs across input variations, min, max and average USD, with runs that hit a permission wall thrown out.
- **[senior-manager, section-manager and archive-finished](./skills/agent-ops/session-managers/)** (model-invoked): One session routes your requests to the long-lived session that owns each area, keeps the sidebar filed and archives what is done; `archive-finished` sweeps every session from anywhere and archives the finished ones. Claude desktop app.

### Engineering

- **[fresh-eye](./skills/engineering/fresh-eye/)** (model-invoked): Before a diagnosis or root cause is reported as fact, an independent subagent tries to break it. It sees only the raw evidence, answers blind first, then rules on the claim: confirmed, refuted or can't tell, with evidence and the best alternative.
- **[mob-review](./skills/engineering/mob-review/)** (model-invoked): A spoken pull request walkthrough in your own browser. It reviews the diff, runs the tests and checks the other side of the contract first, then jumps file by file, highlights the lines that matter and narrates each stop out loud.
- **[intent-first-ticket](./skills/engineering/intent-first-ticket/)** (model-invoked): Keep tickets about outcomes, not implementation. Acceptance criteria say what should be true; your own findings go in a separate context section, so the implementer can verify them or do better. Exceptions for scope, contracts and safety.
- **[eval-rubric](./skills/engineering/eval-rubric/)** (model-invoked) and **`/eval-loop`** (user-invoked): Generate, score against a rubric, improve, repeat until the work clears a threshold.

### Productivity

- **[leverage-lens](./skills/productivity/leverage-lens/)** (model-invoked): At the end of a task, name the one cheap move that turns finished work into leverage (a fix to share, a tool to publish, a claim that needs a number), or stay silent.
- **[oss-launch](./skills/productivity/oss-launch/)** (model-invoked): Take a local tool to a public release: prove it with real usage data and benchmarks, package it as a Claude Code plugin, publish, and list it where people look.
- **[catch-up](./skills/productivity/catch-up/)** (model-invoked): Catch up on a topic across Jira, Confluence, Slack, Gmail and GitHub since a date, as one brief of decisions, shipped code, blockers and open questions. It remembers where it found things last time.
- **[article-walkthrough](./skills/productivity/article-walkthrough/)** (model-invoked): Drop an article link and listen to it: the page in its original style, read aloud on your machine (a female Kokoro voice, a male Qwen3-TTS one on request, switchable mid-article), with the current paragraph highlighted and the page scrolling along. Pause, skip paragraphs, change speed. No model tokens per article.
- **[ask-albert](./skills/productivity/ask-albert/)** (user-invoked): Ask which skill here fits your situation.
- **[setup-albertnahas-skills](./skills/productivity/setup-albertnahas-skills/)** (user-invoked): Choose your hooks and core values, install the watch ticker, and turn off older standalone copies.

## Hooks

Off until you switch them on in setup, or idle until you use them.

| Hook | What it does | Starts |
|---|---|---|
| **[git-freshness](./hooks/git-freshness/)** | Warns when the agent reads, greps or edits a git checkout behind origin, and blocks once when it is far behind. Covers shell commands too. | off; switch on in setup |
| **[self-check](./hooks/self-check/)** | Put "self-check" in a prompt and a headless Haiku run checks the work against the request before the session may stop. | off; switch on in setup |
| **datetime** | Adds the current date and time to every prompt. | off; switch on in setup |
| **[core-values](./hooks/core-values/)** | Your engineering standards at session start, and a one-line reminder on each prompt. `/core-values` picks a template. | idle until you create `core-values.yml` |
| **[eval-loop](./hooks/eval-loop/)** | Drives `/eval-loop`'s evaluate-improve cycle on Stop. | idle until a loop runs |
| **senior-manager context** | In the session titled "Senior manager" only: a fresh list of open sessions with each prompt, and old turns trimmed without a model call. | only in that session |

A switched-off git-freshness hook costs about 7 ms per tool call, less than an empty hook (13 ms) because it exits before reading its input. Switched on, it costs 17 to 28 ms (`hooks/git-freshness/bench/latency.py`, 300 runs per cell, macOS, bash 3.2).

## More tools

Standalone, each with its own install:

- **[teamclaude](https://github.com/albertnahas/teamclaude)**: Autonomous sprints with agent teams, and a live dashboard of what they do.
- **[skillmap](https://github.com/albertnahas/skillmap)**: Lint and map the references between your skills, agents, commands and plugins.
- **[hey-claude](https://github.com/albertnahas/hey-claude)**: Say "Hey Claude" and get a Claude Code session with a screenshot of your desktop. A native macOS app.

## License

[MIT](./LICENSE)
