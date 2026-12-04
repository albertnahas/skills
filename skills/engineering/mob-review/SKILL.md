---
name: mob-review
argument-hint: "[pr-url-or-number]"
description: >
  Walk a person through a GitHub pull request out loud, in their own browser, the way a
  senior reviewer sitting next to them would: open the diff, jump file by file in a
  sensible order, speak each step aloud with the macOS `say` command, and explain what
  changed in plain words. Does the real review work first (reads the full diff, checks
  the other side of the contract, runs the tests and the type check) and only then starts
  the tour, so every claim made out loud is one that was actually verified. Use this when
  the user says "mob review", "walk me through this PR", "review this pull request with
  me", "talk me through the changes", "explain this diff", "open the PR and go through
  it", or asks for a guided or narrated code review. Also use it when they hand over a
  GitHub pull request URL and ask for a detailed or thorough review rather than a written
  summary. Not for silent written reviews (use a normal review for that) and not for
  posting comments, that is an explicit follow-up step at the end.
---

# Mob Review

A spoken, browser-driven pull request walkthrough. The user watches their own screen and
listens; you drive the page and narrate.

## The one rule

**Do the whole review before you say a word.** The tour is a presentation of work already
done, not thinking out loud. If you narrate a diff you have not read and verified, you will
confidently say something wrong, out loud, to a person who is trusting the tone of your
voice. Never do that.

## Phase 1: Review it properly (no browser yet)

1. **Resolve the PR.** Accept a URL, a bare number, or nothing (then use the current
   branch's PR). Work out the repo from the URL or the working directory; never assume
   it. The backend half of a feature often lives in a different repo from the frontend.

2. **Read the real diff**, not the description:
   ```bash
   gh pr view <n> --json number,title,author,state,isDraft,body,headRefName,baseRefName,additions,deletions,changedFiles
   gh pr diff <n> > "${TMPDIR:-/tmp}/pr<n>.diff"
   ```
   Split out the source files and read every one. Skim the test files for intent (a deleted
   assertion often documents a deliberate behaviour change better than the PR body does).

3. **Check the other side of the contract.** A frontend PR is only correct if the server
   actually sends that shape: open the serializer, the view template, the params filter.
   A backend PR is only safe if the clients that read it still work. Verify, never infer
   from a name.

4. **Check the base.** If the PR is stacked, read the base branch, not `master`. Note if
   the branch is behind its base. If the PR is a draft, remember that CI has likely run
   nothing, so local checks are the only evidence that exists.

5. **Run things.** The relevant test suites and the repo's type check. Jest does not type
   check, so a pure rename can pass every test and still not compile. If a suite fails,
   re-run it in isolation and on the base branch before calling it a regression, that is
   how you tell a real break from a flake.

6. **Write down your findings** before the tour. You will need them at the end.

## Phase 2: Plan the tour

Do not follow GitHub's file order; it is alphabetical and tells no story. Order the stops
so each one makes the next one obvious. What usually works:

1. **The contract**: the types or schema. What shape changed.
2. **The logic**: the helpers or service that interpret that shape.
3. **The behaviour change**: the one or two places where the app now does something
   different. This is the heart of the review; spend the most time here.
4. **The call sites**: how consumers were updated.
5. **Tests last**, and only if asked. They are usually the same rename repeated.

Aim for five or six stops. More than that and attention is gone.

## Phase 3: Open the browser

Invoke the `claude-in-chrome` skill first, then load the tools you need in **one**
`ToolSearch` call:

```
select:mcp__claude-in-chrome__tabs_context_mcp,mcp__claude-in-chrome__navigate,mcp__claude-in-chrome__computer,mcp__claude-in-chrome__javascript_tool
```

Call `tabs_context_mcp` once, then navigate to `https://github.com/<org>/<repo>/pull/<n>/files`.
Then load the helpers described in the next phase, before the first stop.

## Phase 4: Jump to the file and highlight the lines that matter

Load the helpers **once** at the start of the tour: read
`${CLAUDE_SKILL_DIR}/browser-helpers.js` and paste its contents into `javascript_tool`.

Then each stop is a single call:

```js
await __mob('src/helpers/billing.ts', [
  'const hasValue = profile.entries.some',     // the old line
  'const identifier = findIdentifier(values)', // what replaced it
])
```

It jumps to the file, paints an orange band across each matching row, flashes them, scrolls
the first into view, and tells you which snippets it could not find. **Highlight the
before/after pair**, not just the new line: seeing them framed together is what makes the
change land. Two or three rows per stop; highlighting ten highlights nothing.

Two things the helper exists to work around, so do not try to do this by hand:

- GitHub's changes view is virtualised. Scrolling to a text match or a file header **does
  not work**: the node exists but the view will not move. The only reliable way in is the
  per-file anchor, `diff-` + SHA-256 of the repo-relative path.
- Snippets must be searched **inside that file's container**. A common string like
  `values: [` will otherwise match a test file thirty files earlier, and you will
  narrate the wrong code.

Fine-tune position with `computer` → `scroll`, **3 or 4 ticks at a time**; more overshoots
into the next file. Screenshot at `scale: 0.6`: perfectly readable, a quarter of the
tokens. Take one after each `__mob` call to confirm the user is seeing what you think.

## Phase 5: Narrate each stop

At every stop, do both:

1. **Speak it.** One or two sentences, out loud:
   ```bash
   say -r 195 "Step three. This is the real fix. The old check only asked whether any field was filled in, so a half-empty form would have slipped through."
   ```
   `-r 195` is a comfortable pace. Offer `say -v '?'` if they want a different voice.

2. **Write the same thing short**, plus the one detail worth their eye: a line number, a
   thing you verified, a risk. Two or three lines. The spoken part carries the idea; the
   written part is what they can scroll back to.

### How to talk

- **Fewest words that carry the idea.** They asked for a walkthrough, not a lecture.
- **Plain language.** Say "the server's name for this field", not "the API type constant".
  If a term needs explaining, it is the wrong term.
- **Point at the screen.** "Line 29 on the left" beats a description of the code.
- **Say what it means, not what it says.** They can read the diff. Tell them why it
  matters, what it used to do, and what could go wrong.
- **Lead with the verdict at each stop**: "this one is the real fix", "this one is just a
  rename", so they know how hard to concentrate.
- No em dashes in anything spoken or written.

## Phase 6: Close out

Say what the whole thing amounts to in one or two sentences, then offer the two real next
steps: keep going into the parts you skipped, or turn your findings into inline comments on
the PR. **Posting comments needs explicit go-ahead each time**: never post as part of the
tour.

## Gotchas

- Never click **Submit review**, **Close**, **Merge**, **Approve**, or any delete control.
  You are driving the user's own authenticated session. Read-only, always.
- Avoid anything that could open a browser dialog; a modal freezes the whole session.
- If a browser call fails two or three times, stop and say so. Do not keep poking.
- Leave the tab open at the end, the user is looking at it. `__mobClear()` removes the
  highlights if they ask; a plain reload also clears them.
- The helpers live on `window`, so they survive in-page navigation but not a reload. If a
  `__mob` call throws "not defined", paste `browser-helpers.js` in again.
