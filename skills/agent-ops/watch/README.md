# watch

Wake a Claude Code session only when a Slack thread or channel, GitHub PR or Jira ticket really changes.

A session that polls a PR every few minutes pays for every look in context. `watch` moves the looking out of the session: a launchd job checks on an interval, and only a real change sends the session one message.

- GitHub and Jira checks are plain CLI calls (`gh`, `acli`): no model, no tokens.
- Slack reads run in one fresh headless Haiku call per tick, and only while a Slack watch exists.
- The watching session pays nothing for a quiet tick; a change arrives as one message.
- Bot comments and CI re-runs going pending are not changes. PRs stop when merged or closed, tickets at Done.
- A failed send is retried for 3 ticks, then becomes a macOS banner and a log line, so nothing is lost or sent twice.

**Requirements:** macOS, the Claude desktop app (it addresses sessions by title), and `gh`, `acli` or the Slack MCP for the sources you watch.

**Setup:** ask Claude to "set up watch", or run `bash scripts/install.sh` from this folder. Then "watch <url>".
