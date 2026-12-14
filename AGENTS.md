# AGENTS.md

Read [CLAUDE.md](CLAUDE.md) first and follow it. It holds the project instructions for every agent, not only Claude Code. Where this file and CLAUDE.md differ, CLAUDE.md wins.

What CLAUDE.md does not say for agents that are not Claude Code:

- The hooks in `.claude/settings.json` and the skills in `.claude/skills/` run only in Claude Code. Run `LINT_FILE=<path> make lint-file` yourself on each `.py`, `.md`, `.yml`/`.yaml` or `.sh` file you change.
- The pre-PR gate is a Claude Code hook, so it does not stop you. Get the branch diff reviewed before you open a pull request.
- Where CLAUDE.md names a Claude Code tool (subagents, the Task List), use your harness's nearest equivalent, or do the step yourself.
