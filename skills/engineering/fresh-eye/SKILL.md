---
name: fresh-eye
description: Before a finding is reported as established (a diagnosis, a root cause, an incident cause, a claim about how a system behaves), have an independent subagent try to break it. The subagent gets only the raw evidence and a neutral question, never this session's reasoning or favoured answer, and returns confirmed, refuted or can't tell, each with evidence, plus the most likely alternative. Use when about to state a root cause or diagnosis, when the user asks "are you sure", "double-check this", "verify this finding", "get a second opinion", or when a conclusion rests on one line of reasoning. Not for reviewing code diffs.
---

# Fresh eye

A session that has spent an hour on a diagnosis is the worst judge of it: every piece of evidence was read through the hypothesis. A second agent that is handed the hypothesis does no better, because it goes looking for support. So the checker gets the evidence and the question, never the answer.

## 1. Write the finding down as one claim

One sentence, falsifiable, specific: "Rows render grey because `loadParticipant` throws when one participant is missing", not "it's a data issue". If the finding is several claims, check the load-bearing one.

## 2. Build the evidence pack: raw material only

Include:
- The **symptom** as observed: what happened, where, when, how often. The reporter's words or the log line, copied from the source, not a summary passed along by someone else. A paraphrase quietly carries the hypothesis ("greyed rows in the list" when the report said "the discussion is greyed out").
- **Where to look**: repos and refs (a commit or `origin/main`, never a stale checkout), log queries, dashboards, commands that reproduce it. The checker should verify on its own, not trust excerpts.
- **Raw excerpts** that are hard to reach (a log line from a system the subagent cannot query), quoted verbatim with their source.

Leave out:
- Your hypothesis, your reasoning, which files you think matter and why, anything you ruled out.
- Loaded words: "the bug", "obviously", "the culprit", "as expected".
- The person or session that proposed it, and how confident they were.

If an excerpt only makes sense with your interpretation attached, it is reasoning, not evidence: replace it with where to look.

## 3. Ask, in two stages

Launch one fresh subagent (`general-purpose`, the same model as this session or stronger; never a cheaper one). Name it so you can continue it.

**Stage 1, blind.** Send only the pack and an open question about the symptom:

```
You are investigating independently. Nobody has told you the answer, and you should not assume there is a single one.
Symptom: <verbatim>
Where to look: <repos and refs, queries, commands>
Raw evidence: <verbatim excerpts with sources>
Question: <open question about the symptom, e.g. "What causes X?">
Read the sources yourself. Answer with: your best explanation, the evidence for it (file:line, log line, command output), what you checked that rules things out, and how confident you are. Read-only: change nothing.
```

**Stage 2, the claim.** After stage 1 returns, continue the same subagent (`SendMessage` to its name) with the claim as a neutral yes-or-no question:

```
Separately: is this statement true? "<the claim>"
Try to refute it first: look for evidence that contradicts it, a step that does not hold, or a cause that fits the symptom better.
Return exactly:
Verdict: CONFIRMED | REFUTED | CAN'T TELL
Evidence for: <file:line / log / output, or "none found, looked in X">
Evidence against: <same>
Most likely alternative: <the best competing explanation, even if weaker, with its evidence>
What would settle it: <the one check or data point that would decide it>
```

Stage 1 is what makes this independent: the checker commits to its own answer before it ever sees yours. If you cannot continue a subagent in this harness, put both stages in one prompt, the open question first, and ask it to answer stage 1 in full before reading stage 2.

## 4. Report it as it came back

- **CONFIRMED**, and stage 1 found the same cause on its own: report the finding as established, citing the independent check.
- **CONFIRMED**, but stage 1 found something else: report both. The finding holds, and there may be a second cause.
- **REFUTED**: do not report the finding as established. Show the counter-evidence and the alternative, and investigate from there.
- **REFUTED as worded, mechanism holds** (the cause is right but the claim names the wrong part, or covers more cases than the evidence does): report the corrected claim the checker's evidence supports, not the original.
- **CAN'T TELL**: report the finding as a hypothesis, with "what would settle it" as the next step.

Never argue with the verdict inside the check, and never re-run it with a better-worded prompt until it agrees. That is shopping for a verdict. If you have new evidence, add it to the pack and run a fresh subagent, saying in the report that it was a second run and why.
