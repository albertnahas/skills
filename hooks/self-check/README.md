# Self-Check Hook System

Agent checker pattern for Claude Code, when you include **"self-check"** in your prompt, a verification agent automatically validates the output before the session ends.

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

In `~/.claude/settings.json`, the hooks are registered under:
- `UserPromptSubmit` → `capture-prompt.sh`
- `Stop` → `verify-on-stop.sh`

## Files

```
~/.claude/hooks/self-check/
├── capture-prompt.sh     # Detects keyword, saves state
├── verify-on-stop.sh     # Runs verification agent on Stop
├── state/                # Session state files (auto-cleaned)
│   └── {session_hash}.json
└── README.md
```
