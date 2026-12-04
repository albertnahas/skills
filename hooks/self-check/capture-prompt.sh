#!/bin/bash
# UserPromptSubmit hook: Detects "self-check" keyword and saves prompt state
# When the user includes "self-check" in their prompt, this captures the
# original request so the Stop hook can run a verification agent.
case "${CLAUDE_PLUGIN_OPTION_SELF_CHECK:-}" in true|1) ;; *) exit 0 ;; esac  # off unless switched on in the plugin config
[ -z "${SELF_CHECK_CHILD:-}" ] || exit 0  # the verifier's own headless run never self-checks
set -euo pipefail

INPUT=$(cat)

USER_MESSAGE=$(echo "$INPUT" | jq -r '.userMessage // .user_message // .prompt // ""')
SESSION_ID=$(echo "$INPUT" | jq -r '.session_id // ""')

# Nothing to do without a message or session
[[ -z "$USER_MESSAGE" || -z "$SESSION_ID" ]] && exit 0

# Check for the "self-check" keyword (case-insensitive)
if echo "$USER_MESSAGE" | grep -qiE 'self-check'; then
  STATE_DIR="${CLAUDE_PLUGIN_DATA:-$HOME/.cache}/self-check"
  mkdir -p "$STATE_DIR"

  # Hash session ID for safe filenames
  SESSION_HASH=$(echo -n "$SESSION_ID" | shasum -a 256 | cut -d' ' -f1 | head -c 16)
  STATE_FILE="$STATE_DIR/${SESSION_HASH}.json"

  # Save the original prompt (strip the keyword itself for cleaner verification)
  CLEAN_PROMPT=$(echo "$USER_MESSAGE" | sed -E 's/[Ss]elf-[Cc]heck//g' | sed 's/^[[:space:]]*//' | sed 's/[[:space:]]*$//')

  jq -n \
    --arg prompt "$CLEAN_PROMPT" \
    --arg full_prompt "$USER_MESSAGE" \
    --arg ts "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
    '{prompt: $prompt, full_prompt: $full_prompt, timestamp: $ts, verified: false, attempt: 0}' \
    > "$STATE_FILE"

  echo "Self-check activated: output will be verified against your request when the agent finishes."
fi

exit 0
