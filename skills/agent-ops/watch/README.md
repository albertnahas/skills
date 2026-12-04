# watch

Wake a Claude Code session only when something it cares about really changes: a Slack channel, a mention of you or your team anywhere, a DM, a thread, a GitHub PR, a Jira ticket.

A session that polls pays for every look in its own context. `watch` moves the looking out: one launchd job checks on an interval, and only a real change sends the session one `[watch]` message.

- GitHub and Jira checks are plain CLI calls (`gh`, `acli`): no model, no tokens.
- All Slack reads of a tick happen in one headless Haiku run that only copies results; code dedupes, routes and decides. A second run fetches full text only for lines about to be sent.
- Each Slack message goes to exactly one session: the highest-priority source that wants it.
- Outside working hours, or with no watches, a tick exits before any read.
- A failed send is retried for 3 ticks, then becomes a macOS banner and a log line. A session that was away gets what it missed when it resumes (the plugin's SessionStart hook).

**Requirements:** macOS, the Claude desktop app (it addresses sessions by title), and `gh`, `acli` or the Slack plugin signed in for the sources you watch.

**Setup:** see [`SKILL.md`](./SKILL.md#set-up-once-per-person), or `/setup-albertnahas-skills`. Pair it with [`mentions-drafts`](../mentions-drafts/) for reply drafts you send yourself.
