# Self-Check Hook System

Agent checker pattern for Claude Code: when you include **"self-check"** in your prompt, a verification agent automatically validates the output before the session ends.

## How it works

```
User prompt with "self-check" keyword
    ↓
UserPromptSubmit hook captures & saves prompt → state file
    ↓
Claude works normally on the task
    ↓
Agent finishes (Stop event fires)
    ↓
Stop hook detects active self-check state
    ↓
Spawns verifier agent (claude --model haiku)
    ↓
Verifier evaluates: completeness, correctness, quality, alignment
    ↓
PASS → clean up, allow stop
FAIL → exit 2 (blocks stop), feeds back issues → agent continues fixing
```

## Usage

Just include "self-check" anywhere in your prompt:

```
self-check Refactor the auth middleware to use JWT validation
```

```
Build the notification system with real-time updates. self-check
```

## Safety mechanisms

- **Max 2 verification attempts**: prevents infinite correction loops
- **120s timeout** on verifier agent
- **Stale state cleanup**: files older than 2h auto-deleted
- **Graceful degradation**: if `claude` CLI unavailable or verifier errors, stop is allowed
- **Confidence threshold**: passes at >=85% completeness

## Configuration

Off until switched on: run `/albertnahas-skills:setup-albertnahas-skills` and choose **self-check**. The plugin registers `capture-prompt.sh` on UserPromptSubmit and `verify-on-stop.sh` on Stop. State lives in the plugin data folder (`$CLAUDE_PLUGIN_DATA/self-check/`) and is cleaned after 2 hours. The 120 s limit applies where `timeout` or Homebrew's `gtimeout` exists; stock macOS runs the verifier without one. The verifier's own headless run never self-checks.

## Known limits

- The keyword is matched anywhere in a submitted prompt, including text that reaches the session as a prompt from somewhere else (a pasted log, a message from another session). Such a turn gets verified too. Write the keyword only when you mean it.
- One Haiku call per checked turn, two at most.
