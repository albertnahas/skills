# Changelog

## 0.1.1 (2026-12-04)

- `setup-albertnahas-skills`: quote its description, so strict YAML parsers and `npx skills` see it.
- self-check README: describe the plugin wiring and its known limits.
- READMEs for `eval-rubric` and `setup-albertnahas-skills`.

## 0.1.0 (2026-12-04)

First public release, one plugin for the whole setup.

- Skills: `watch`, `find-session`, `token-spend`, `skill-cost`, `senior-manager`, `section-manager`, `fresh-eye`, `mob-review`, `eval-rubric`, `leverage-lens`, `oss-launch`, `catch-up`, `ask-albert`, `setup-albertnahas-skills`.
- Commands: `/core-values`, `/eval-loop`.
- Hooks: `git-freshness`, `self-check` and `datetime` (off until switched on in setup), `core-values`, `eval-loop` and the senior-manager context module.
- Merged in from their own repos: git-freshness 1.1, claude-core-values, claude-session-managers, eval-loop, claude-token-spend.
