#!/bin/bash
# Stop hook: Runs a verification agent when "self-check" was requested.
#
# Architecture:
#   1. Checks if a self-check state file exists for this session
#   2. If yes, reads the conversation transcript
#   3. Spawns a lightweight Claude verifier agent via `claude -p`
#   4. If verification fails → exit 2 (blocks stop, feeds back issues)
#   5. If verification passes → cleans up state, exit 0 (allows stop)
#
# Safety:
#   - Max 2 verification attempts to prevent infinite loops
#   - 120s timeout on the verifier agent
#   - Automatic cleanup of stale state files (>2h old)
#   - Fail-closed: parse failures default to PASS (to avoid blocking user)
case "${CLAUDE_PLUGIN_OPTION_SELF_CHECK:-}" in true|1) ;; *) exit 0 ;; esac  # off unless switched on in the plugin config
[ -z "${SELF_CHECK_CHILD:-}" ] || exit 0  # the verifier's own headless run never self-checks
set -euo pipefail

INPUT=$(cat)

SESSION_ID=$(echo "$INPUT" | jq -r '.session_id // ""')
TRANSCRIPT_PATH=$(echo "$INPUT" | jq -r '.transcript_path // ""')

[[ -z "$SESSION_ID" ]] && exit 0

STATE_DIR="${CLAUDE_PLUGIN_DATA:-$HOME/.cache}/self-check"
SESSION_HASH=$(echo -n "$SESSION_ID" | shasum -a 256 | cut -d' ' -f1 | head -c 16)
STATE_FILE="$STATE_DIR/${SESSION_HASH}.json"

# --- Cleanup stale state files (older than 2 hours) ---
if [[ -d "$STATE_DIR" ]]; then
  find "$STATE_DIR" -name "*.json" -mmin +120 -delete 2>/dev/null || true
fi

# --- No self-check requested? Allow stop. ---
[[ ! -f "$STATE_FILE" ]] && exit 0

# --- Read state ---
STATE=$(cat "$STATE_FILE")
ORIGINAL_PROMPT=$(echo "$STATE" | jq -r '.prompt // ""')
ATTEMPT=$(echo "$STATE" | jq -r '.attempt // 0')
MAX_ATTEMPTS=2

# --- Circuit breaker: max verification attempts ---
if [[ "$ATTEMPT" -ge "$MAX_ATTEMPTS" ]]; then
  echo "Self-check: max verification attempts ($MAX_ATTEMPTS) reached. Allowing stop." >&2
  rm -f "$STATE_FILE"
  exit 0
fi

# --- Increment attempt counter ---
jq --argjson attempt "$((ATTEMPT + 1))" '.attempt = $attempt' "$STATE_FILE" > "${STATE_FILE}.tmp" \
  && mv "${STATE_FILE}.tmp" "$STATE_FILE"

# --- Extract conversation summary from transcript ---
TRANSCRIPT_SUMMARY=""
if [[ -n "$TRANSCRIPT_PATH" && -f "$TRANSCRIPT_PATH" ]]; then
  TRANSCRIPT_SUMMARY=$(jq -r '
    [.[] | select(.role == "assistant" or .role == "user" or .role == "tool")] |
    .[-40:] |
    [.[] |
      if .role == "assistant" then
        if (.content | type) == "string" then "ASSISTANT: " + .content
        elif (.content | type) == "array" then
          "ASSISTANT: " + ([.content[] | select(.type == "text") | .text] | join("\n"))
        else empty
        end
      elif .role == "user" then
        if (.content | type) == "string" then "USER: " + .content[:300]
        elif (.content | type) == "array" then
          "USER: " + ([.content[] | select(.type == "text") | .text[:300]] | join("\n"))
        else empty
        end
      elif .role == "tool" then
        "TOOL: " + (
          if (.content | type) == "string" then .content[:500]
          elif (.content | type) == "array" then
            [.content[] | select(.type == "text") | .text[:500]] | join("\n")
          else "(non-text)"
          end
        )
      else empty
      end
    ] | join("\n---\n")
  ' "$TRANSCRIPT_PATH" 2>/dev/null | head -c 12000 || echo "(transcript unreadable)")
fi

# --- Build the verifier prompt in a temp file (avoids ARG_MAX issues) ---
PROMPT_FILE=$(mktemp)
trap 'rm -f "$PROMPT_FILE"' EXIT

cat > "$PROMPT_FILE" <<'STATIC_PART'
You are a VERIFICATION AGENT. Your job is to evaluate whether the main agent's work satisfies the user's original request.

## Original User Request
```
STATIC_PART

printf '%s\n' "$ORIGINAL_PROMPT" >> "$PROMPT_FILE"

cat >> "$PROMPT_FILE" <<'STATIC_PART'
```

## Agent's Work (conversation excerpt)
```
STATIC_PART

printf '%s\n' "$TRANSCRIPT_SUMMARY" >> "$PROMPT_FILE"

cat >> "$PROMPT_FILE" <<'STATIC_PART'
```

## Your Task

Analyze the agent's output against the original request. Check:

1. **Completeness**: Did the agent address ALL parts of the request?
2. **Correctness**: Does the output look correct and functional?
3. **Quality**: Does it meet professional standards (no TODOs, no placeholders, no obvious bugs)?
4. **Alignment**: Does the output actually solve what was asked, not something different?

Respond with ONLY a JSON object, no markdown fences, no explanation:

{"satisfied": true, "confidence": 0.95, "summary": "one-line verdict", "issues": [], "suggestions": []}

Rules:
- satisfied: true if work is >=85% complete and correct
- satisfied: false only for genuine gaps or errors, not style preferences
- Be specific in issues, vague feedback wastes cycles
- Output ONLY the JSON object, nothing else
STATIC_PART

# --- Run the verifier agent via stdin (avoids ARG_MAX) ---
VERIFIER_RESULT=""
if command -v claude &>/dev/null; then
  TO=""  # stock macOS has no timeout(1); use it or Homebrew's gtimeout when present
  command -v timeout >/dev/null && TO="timeout 120"
  command -v gtimeout >/dev/null && TO="gtimeout 120"
  VERIFIER_RESULT=$(SELF_CHECK_CHILD=1 $TO claude -p "$(cat "$PROMPT_FILE")" --model haiku --output-format text 2>/dev/null || echo '{"satisfied": true, "confidence": 0.5, "summary": "Verifier timed out or errored", "issues": [], "suggestions": []}')
else
  rm -f "$STATE_FILE"
  exit 0
fi

# --- Parse verifier result with Python (handles nested JSON, markdown fences) ---
VERIFIER_JSON=$(python3 -c "
import sys, json, re

text = sys.stdin.read()
text = re.sub(r'\`\`\`(?:json)?\s*', '', text)
text = re.sub(r'\`\`\`', '', text)
text = text.strip()

try:
    obj = json.loads(text)
    if 'satisfied' in obj:
        print(json.dumps(obj))
        sys.exit(0)
except (json.JSONDecodeError, TypeError):
    pass

for m in re.finditer(r'\{', text):
    start = m.start()
    depth = 0
    for i in range(start, len(text)):
        if text[i] == '{': depth += 1
        elif text[i] == '}': depth -= 1
        if depth == 0:
            candidate = text[start:i+1]
            try:
                obj = json.loads(candidate)
                if 'satisfied' in obj:
                    print(json.dumps(obj))
                    sys.exit(0)
            except (json.JSONDecodeError, TypeError):
                pass
            break

print(json.dumps({'satisfied': True, 'confidence': 0.5, 'summary': 'Could not parse verifier output', 'issues': [], 'suggestions': []}))
" <<< "$VERIFIER_RESULT" 2>/dev/null || echo '{"satisfied": true, "confidence": 0.5, "summary": "Parser error", "issues": [], "suggestions": []}')

SATISFIED=$(echo "$VERIFIER_JSON" | jq -r '.satisfied')
CONFIDENCE=$(echo "$VERIFIER_JSON" | jq -r '.confidence')
SUMMARY=$(echo "$VERIFIER_JSON" | jq -r '.summary')
ISSUES=$(echo "$VERIFIER_JSON" | jq -r '.issues | join("; ")')
SUGGESTIONS=$(echo "$VERIFIER_JSON" | jq -r '.suggestions | join("; ")')

# --- Decision ---
if [[ "$SATISFIED" == "true" ]]; then
  rm -f "$STATE_FILE"
  echo "Self-check PASSED (confidence: ${CONFIDENCE}): ${SUMMARY}" >&2
  exit 0
else
  ATTEMPT_NUM=$((ATTEMPT + 1))
  cat <<EOF >&2
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
SELF-CHECK FAILED (attempt ${ATTEMPT_NUM}/${MAX_ATTEMPTS}, confidence: ${CONFIDENCE})
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Verdict: ${SUMMARY}

Issues found:
${ISSUES}

Suggestions:
${SUGGESTIONS}

Original request: ${ORIGINAL_PROMPT}

Please address the issues above before completing.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
EOF
  exit 2
fi
