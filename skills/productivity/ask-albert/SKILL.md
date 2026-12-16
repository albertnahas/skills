---
name: ask-albert
description: Ask which skill in this collection fits your situation. A router over the other skills.
disable-model-invocation: true
---

# Ask Albert

Before telling the user what a skill does, read its `SKILL.md` at `${CLAUDE_SKILL_DIR}/../../*/<name>/SKILL.md`. The lines below are for orientation only.

## By situation

- **Waiting on something outside the session** (a PR's CI, a reply in a Slack thread, a ticket moving): `watch`. It checks from a separate process and wakes the session only on a real change, so waiting costs the session nothing.
- **Slack mentions and DMs piling up**: `watch` with a mentions source, plus `mentions-drafts` to turn each one into a reply draft you send yourself.
- **Looking for an earlier session** ("where did I work on X"): `find-session`.
- **Deciding whether a skill is worth running, or which model to run it on**: `skill-cost`. **Where the tokens go overall**: `token-spend`.
- **Many long-lived sessions to keep track of** (desktop app): `senior-manager` routes work to the session that owns each area; each area's session runs `section-manager`.
- **About to report a root cause or diagnosis**, or asked "are you sure?": `fresh-eye`.
- **Output that must clear a quality bar** (a plan, a report, copy): `/eval-loop` scores it against a rubric and iterates.
- **Reviewing a pull request with someone, or wanting to understand one**: `mob-review`.
- **Back from time off, or picking up a topic others moved**: `catch-up`.
- **An article to get through, eyes or ears**: `article-walkthrough` turns the link into a narrated, auto-scrolling page.
- **Finished a task**: `leverage-lens` checks whether it holds a cheap win worth sharing. Add it to `CLAUDE.md` to run it every time.
- **A local tool that works and others could use**: `oss-launch`.

## Flows

- Ship a tool: build it, `skill-cost` to show what it costs, `oss-launch` to publish it. `leverage-lens` is often what spots it.
- Babysit long work: open the PR, `watch` it, close the session's polling loop. When it pings, act; when you come back days later, `find-session` gets you to the session.

Hooks (stale-checkout guard, self-check, date and time, core values) are switched on with `/setup-albertnahas-skills`.

If nothing fits, say so plainly rather than stretching a skill to cover it.
