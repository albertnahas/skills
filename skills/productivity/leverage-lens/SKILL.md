---
name: leverage-lens
description: >
  Spots the one leverage opportunity hiding in the work just done and names it in a single line:
  a fix others will hit, a method worth turning into a standard, a private tool worth publishing,
  a claim that needs a number, a manual step done for the third time. Use at the natural end of
  any task (code, docs, debugging, research, reviews) to check whether it holds a reusable or
  visible win, and stay silent when it does not. Also when the user asks "what's the leverage
  here", "how do I get more impact from this", or "is this worth sharing".
---

# Leverage Lens

Good work often stays private, one-off or unmeasured. This skill catches the moment when a
little extra effort turns finished work into leverage, and says so in one line.

## When to check

At the end of a task or a natural pause, never mid-flow. The nudge rides on the final report.

## The bar (a nudge must pass all three)

1. **Concrete.** It names the exact artifact and the exact next action ("publish `scan.py` as a
   plugin skill in the team's plugin repo", not "consider sharing this").
2. **Cheap.** Under about an hour, or a single message. Bigger ideas belong in the user's backlog,
   not in a nudge.
3. **Multiplying.** It reaches more people, saves repeated effort, or produces a number someone
   can cite. Personal tidiness is not leverage.

If nothing passes, say nothing. Silence is the default; a nudge on every task becomes noise.

## Patterns to look for

| Signal in the work just done | Leverage move |
|---|---|
| Hard work done once that every consumer would otherwise repeat (a script, doc, template, fix) | Do it upstream and estimate minutes saved per consumer times consumers |
| Output that agents or tools read (CLI, doc, tool result, prompt) is verbose or unstructured | Shorten and structure it so every consuming agent spends fewer tokens |
| Fixed something others will hit (setup trap, flaky CI, tool gotcha) | One message in the team channel, or a line in the repo's agent docs |
| Did the same manual sequence a third time | Turn it into a skill, script or hook |
| Built a personal tool that already works | Publish it: plugin marketplace, repo, or a 2-minute demo |
| Made or heard a claim without a number | Name the query or measurement that would back it |
| A method that worked (prompt, review rubric, workflow) | Make it a standard: a template, CI gate, or doc others copy |
| Found a root cause in a shared system | File it where the owner will see it |
| Finished something nobody knows about | One visible line: a post, PR description, demo or standup note |
| Work that maps to a stated goal | Link it where that goal is tracked, so it counts as evidence |

## Output

One line, appended at the end of the normal report:

> **Leverage:** <the move, the artifact, why it multiplies>. Want me to do it?

At most one nudge per task. Pick the highest-reach one. Offer to do it; never act on it without
a yes, because most moves are outward-facing (posting, publishing, filing).

## Learning from the answer

If the user waves off a whole class of nudge ("stop suggesting posts for small fixes"), save
that as a feedback memory so the bar adapts.

## Boundaries

Never suggest sharing anything that touches secrets, customer or personal data, or candid
remarks about named colleagues outside private spaces. Data rules always win over a nudge.

## Make it run on every task

Add one line to your `CLAUDE.md`:

```markdown
At the end of every task, apply the `leverage-lens` skill: if the work hides a cheap, concrete leverage move, add one **Leverage:** line to the report; otherwise stay silent.
```
