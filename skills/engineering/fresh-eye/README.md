# fresh-eye

Before a diagnosis goes out as the answer, let an independent agent try to break it.

The session that found a root cause is the worst judge of it, and a second agent handed the hypothesis tends to come back agreeing. So the checker gets only the raw evidence and a neutral question, in two stages:

1. **Blind:** the symptom, where to look, and an open question ("what causes this?"). It commits to its own answer first.
2. **The claim:** asked as a plain yes-or-no question, refute first. It returns CONFIRMED, REFUTED or CAN'T TELL, the evidence each way, the most likely alternative, and the one check that would settle it.

The session then reports what came back, including "the cause is right but the claim is worded wrong", and never re-runs the check until it agrees.

**Tested on two real findings with known answers:**
- A claim that a quiet tick of the `watch` script makes a model call (known false). Verdict REFUTED, with the code path. The checker also named the two edge cases where a quiet tick does call the model.
- A production diagnosis that had already been confirmed independently. Stage 1, blind, found the same mechanism (a request that fails leaves a row stuck on its loading placeholder). Stage 2 marked the claim REFUTED as worded: the failing lookup is not a conversation participant, and only one kind of row takes that path. Both points checked out in the source.

For findings, not code diffs.

## Prior art

- [`doubt-driven-development`](https://github.com/addyosmani/agent-skills/tree/main/skills/doubt-driven-development) in addyosmani/agent-skills: a fresh-context adversarial review of every non-trivial decision before it stands.
- [`challenging`](https://github.com/oaustegard/claude-skills/tree/main/challenging) in oaustegard/claude-skills: a cross-context adversarial review of deliverables (posts, recommendations, analyses, code) before shipping.

fresh-eye narrows this to findings about a system (diagnoses, incident causes), and adds the blind first stage: the checker answers the open question before it ever sees the claim.
