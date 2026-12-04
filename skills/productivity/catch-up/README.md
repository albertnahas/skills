# catch-up

"Catch me up on the Postgres upgrade since March." One brief from Jira, Confluence, Slack, Gmail and GitHub.

One subagent per source searches in parallel and summarizes; the skill merges them into decisions, shipped code, work in progress, blockers and open questions, with links. It saves the brief and remembers which channels, spaces and repos were relevant, so the next catch-up on that topic starts from there. Read-only: it never posts or edits anything.

Uses whatever is connected (Atlassian, Slack and Gmail connectors, `gh`); a missing source is skipped, not fatal.
