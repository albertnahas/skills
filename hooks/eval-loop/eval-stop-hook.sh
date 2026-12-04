#!/bin/bash

# Eval Loop Stop Hook
# Intercepts session exit when an eval-loop is active.
# Two-phase cycle:
#   Phase "work"     → Claude just did work → inject eval prompt
#   Phase "evaluate" → Claude just evaluated → check verdict
#     PASS    → allow exit
#     ITERATE → inject fix prompt with feedback

set -euo pipefail

HOOK_INPUT=$(cat)
STATE_FILE=".claude/eval-loop.local.md"

# No active loop → allow exit
if [[ ! -f "$STATE_FILE" ]]; then
  exit 0
fi

# ── Parse frontmatter ──────────────────────────────────────────────
FRONTMATTER=$(sed -n '/^---$/,/^---$/{ /^---$/d; p; }' "$STATE_FILE")
ITERATION=$(echo "$FRONTMATTER" | grep '^iteration:' | sed 's/iteration: *//')
MAX_ITERATIONS=$(echo "$FRONTMATTER" | grep '^max_iterations:' | sed 's/max_iterations: *//')
PHASE=$(echo "$FRONTMATTER" | grep '^phase:' | sed 's/phase: *//')
PASS_THRESHOLD=$(echo "$FRONTMATTER" | grep '^pass_threshold:' | sed 's/pass_threshold: *//')

# Session isolation, only enforce if state file has a real session_id (not a placeholder)
STATE_SESSION=$(echo "$FRONTMATTER" | grep '^session_id:' | sed 's/session_id: *//' || true)
HOOK_SESSION=$(echo "$HOOK_INPUT" | jq -r '.session_id // ""')
# Skip isolation check if state has no session_id, empty, or "auto" (let any session use the loop)
if [[ -n "$STATE_SESSION" ]] && [[ "$STATE_SESSION" != "auto" ]] && [[ -n "$HOOK_SESSION" ]] && [[ "$STATE_SESSION" != "$HOOK_SESSION" ]]; then
  exit 0
fi

# Validate fields
if [[ ! "$ITERATION" =~ ^[0-9]+$ ]] || [[ ! "$MAX_ITERATIONS" =~ ^[0-9]+$ ]]; then
  echo "⚠️  Eval loop: State file corrupted. Stopping." >&2
  rm "$STATE_FILE"
  exit 0
fi

# Max iterations guard
if [[ $MAX_ITERATIONS -gt 0 ]] && [[ $ITERATION -ge $MAX_ITERATIONS ]]; then
  echo "🛑 Eval loop: Max iterations ($MAX_ITERATIONS) reached." >&2
  echo "   Review the output manually. State file preserved for reference." >&2
  rm "$STATE_FILE"
  exit 0
fi

# ── Read last assistant message from transcript ────────────────────
TRANSCRIPT_PATH=$(echo "$HOOK_INPUT" | jq -r '.transcript_path')
if [[ ! -f "$TRANSCRIPT_PATH" ]] || [[ "$TRANSCRIPT_PATH" == "null" ]]; then
  echo "⚠️  Eval loop: Transcript not found at '$TRANSCRIPT_PATH'. Allowing exit (state preserved)." >&2
  exit 0
fi

if ! grep -q '"role":"assistant"' "$TRANSCRIPT_PATH"; then
  echo "⚠️  Eval loop: No assistant messages in transcript. Allowing exit (state preserved)." >&2
  exit 0
fi

LAST_LINES=$(grep '"role":"assistant"' "$TRANSCRIPT_PATH" | tail -n 100)
set +e
LAST_OUTPUT=$(echo "$LAST_LINES" | jq -rs '
  map(.message.content[]? | select(.type == "text") | .text) | last // ""
' 2>&1)
JQ_EXIT=$?
set -e

if [[ $JQ_EXIT -ne 0 ]]; then
  echo "⚠️  Eval loop: Failed to parse transcript JSON. Allowing exit (state preserved)." >&2
  exit 0
fi

# ── Extract rubric from state file (everything after second ---) ───
RUBRIC_AND_PROMPT=$(awk '/^---$/{i++; next} i>=2' "$STATE_FILE")

# ── Phase routing ──────────────────────────────────────────────────

if [[ "$PHASE" == "work" ]]; then
  # Claude just finished work → force evaluation
  NEXT_ITERATION=$((ITERATION + 1))

  # Update state: phase → evaluate, increment iteration
  TEMP_FILE="${STATE_FILE}.tmp.$$"
  sed "s/^phase: .*/phase: evaluate/" "$STATE_FILE" | \
    sed "s/^iteration: .*/iteration: $NEXT_ITERATION/" > "$TEMP_FILE"
  mv "$TEMP_FILE" "$STATE_FILE"

  EVAL_PROMPT=$(cat <<'EVALEOF'
## Evaluate Your Output

You just completed a task. Now evaluate your own output against the rubric below.

**Instructions:**
1. Read the rubric dimensions, weights, and thresholds
2. Score each dimension honestly (1-10)
3. Calculate the weighted average
4. List specific issues that need fixing (be concrete, file paths, line numbers, exact problems)
5. Output your evaluation in EXACTLY this format:

<eval-scores>
| Dimension | Score | Weight | Weighted | Notes |
|-----------|-------|--------|----------|-------|
| ... | X/10 | XX% | X.X | ... |
| **TOTAL** | | | **X.X/10** | |
</eval-scores>

<eval-verdict>PASS or ITERATE</eval-verdict>

<eval-feedback>
- Specific issue 1 (with file path and what to fix)
- Specific issue 2
- ...
</eval-feedback>

Rules:
- PASS only if weighted total >= THRESHOLD and every dimension >= 5/10
- ITERATE if any dimension is below threshold or overall score is insufficient
- Be HARSH. You are the quality gate. Do not be generous with yourself.
- If you find zero issues, you are not looking hard enough.
EVALEOF
)

  # Append the rubric
  EVAL_PROMPT="$EVAL_PROMPT

### Rubric

$RUBRIC_AND_PROMPT"

  jq -n \
    --arg prompt "$EVAL_PROMPT" \
    --arg msg "📊 Eval Loop, iteration $NEXT_ITERATION | Phase: EVALUATE | Threshold: ${PASS_THRESHOLD:-7.0}/10" \
    '{
      "decision": "block",
      "reason": $prompt,
      "systemMessage": $msg
    }'
  exit 0
fi

if [[ "$PHASE" == "evaluate" ]]; then
  # Claude just evaluated → parse verdict

  # Extract verdict
  VERDICT=$(echo "$LAST_OUTPUT" | perl -0777 -pe 's/.*?<eval-verdict>\s*(.*?)\s*<\/eval-verdict>.*/$1/s' 2>/dev/null || echo "")

  if [[ "$VERDICT" == "PASS" ]]; then
    echo "✅ Eval loop: PASS on iteration $ITERATION" >&2

    # Extract and show final scores
    SCORES=$(echo "$LAST_OUTPUT" | perl -0777 -pe 's/.*?<eval-scores>(.*?)<\/eval-scores>.*/$1/s' 2>/dev/null || echo "")
    if [[ -n "$SCORES" ]]; then
      echo "$SCORES" >&2
    fi

    rm "$STATE_FILE"
    exit 0
  fi

  if [[ "$VERDICT" == "ITERATE" ]]; then
    # Extract feedback
    FEEDBACK=$(echo "$LAST_OUTPUT" | perl -0777 -pe 's/.*?<eval-feedback>(.*?)<\/eval-feedback>.*/$1/s' 2>/dev/null || echo "No specific feedback extracted")

    # Switch back to work phase
    TEMP_FILE="${STATE_FILE}.tmp.$$"
    sed "s/^phase: .*/phase: work/" "$STATE_FILE" > "$TEMP_FILE"
    mv "$TEMP_FILE" "$STATE_FILE"

    FIX_PROMPT=$(cat <<FIXEOF
## Fix Required Issues (Iteration $ITERATION)

The evaluation found issues that must be fixed before this output can pass.

**Issues to fix:**
$FEEDBACK

**Instructions:**
1. Fix EVERY issue listed above
2. Do not introduce new problems while fixing
3. Verify each fix is complete
4. When done with all fixes, indicate you are finished

Do not evaluate again, just fix the issues. The next evaluation will happen automatically.
FIXEOF
)

    jq -n \
      --arg prompt "$FIX_PROMPT" \
      --arg msg "🔧 Eval Loop, iteration $ITERATION | Phase: FIX | Address all feedback items" \
      '{
        "decision": "block",
        "reason": $prompt,
        "systemMessage": $msg
      }'
    exit 0
  fi

  # No verdict found → Claude didn't output eval tags, re-prompt
  TEMP_FILE="${STATE_FILE}.tmp.$$"
  sed "s/^phase: .*/phase: work/" "$STATE_FILE" > "$TEMP_FILE"
  mv "$TEMP_FILE" "$STATE_FILE"

  jq -n \
    --arg prompt "Your evaluation output was not in the required format. Please complete your work, then I will ask you to evaluate." \
    --arg msg "⚠️ Eval Loop, re-prompting (no eval tags detected)" \
    '{
      "decision": "block",
      "reason": $prompt,
      "systemMessage": $msg
    }'
  exit 0
fi

# Unknown phase → allow exit
echo "⚠️  Eval loop: Unknown phase '$PHASE'. Stopping." >&2
rm "$STATE_FILE"
exit 0
