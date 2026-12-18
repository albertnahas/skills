---
name: intent-first-ticket
description: >
  Keeps a ticket about what should be true, not how to build it. Findings from your own
  investigation go in a separate context section, never in the acceptance criteria. Use whenever
  you write, draft, rewrite or file a ticket (Jira, Linear, a GitHub issue) for an autonomous coding
  agent or for a person, especially right after investigating the problem yourself, and before
  calling any create or edit tool.
---

# Intent-first ticket

After an investigation, an agent tends to copy everything it learned into the ticket: file paths,
exact commands, which function to change. The ticket turns into a design doc, and the implementer,
human or agent, follows your path instead of finding a better one or checking yours. Write the
intent; hand over the findings as context.

If the team's ticket-to-PR agent has its own guidance skill (at Doctolib, `doctolib-base:autopilot`,
section "Writing a ticket the autopilot can execute"), read it first and follow it. This skill only
adds the split below.

## Shape

1. **Goal.** One or two sentences: the problem and the outcome, in plain words.
2. **Acceptance criteria.** Each one is observable from outside: what a user, a caller or a check
   sees. Usually three to six.
3. **Constraints.** What must not break or happen (safety, compatibility, an exit-code or API
   contract other code relies on).
4. **Out of scope.** What this ticket deliberately leaves alone.
5. **Investigation (context, not instructions).** What you found: root cause, the files involved,
   evidence, options you ruled out and why. Label it so the implementer may verify it, use it or
   do better. Only when a piece of bulky material is highly relevant and precise (a local diff that
   already solves it, the one log that proves the cause), attach it instead of pasting it, and name
   it here with one line on what it shows. Most tickets need no attachment. Never attach secrets
   or personal data.

## The rule

Acceptance criteria and constraints carry no file paths, commands, code, function names or
step-by-step changes. Move each such detail to the Investigation section, and rewrite the
criterion as the result it was meant to produce.

| Instead of (in the criteria) | Write |
|---|---|
| "Run `git checkout -- package-lock.json` before pulling" | "A rewritten lockfile alone never blocks the update" |
| "The `deps` task uses `npm ci`" | "Installing dependencies leaves no tracked file changed" |
| "Edit lines 40 to 60 of `SKILL.md`" | "No text still tells the user to update by hand" |

## Exceptions (allowed in the criteria)

- **The path is the scope:** "delete these three folders", "only this package changes".
- **A contract between tickets or systems:** a field name, an event name, an exit code, an API shape
  that other work depends on.
- **A safety constraint** that has to be exact to be safe: "never stop a process from a stored pid
  alone".
- **The user asked** for a specific approach.

Keep exceptions rare, and say in one phrase why each one belongs in the criteria.

## Before filing

Reread the criteria and constraints only. If one names a file, a command or a code change and is
not an exception, move it to Investigation and rewrite the criterion as its outcome.
