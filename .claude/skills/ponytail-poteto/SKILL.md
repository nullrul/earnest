---
name: ponytail-poteto
description: Loads Ponytail and Poteto Mode where their plugins are missing, as in project cloud threads. Use on any code change or code review in this repository, when a ponytail or pstack skill is needed, and when a person asks for Poteto Mode.
---

# Ponytail and Poteto Mode

Where the session already has the `ponytail:` and `pstack:` skills, use those and skip this file.

Project cloud threads do not load a repository's plugins. There, fetch the commit that `.claude/settings.json`
pins and read the skill from it. Run from the repository root.

## Ponytail

```bash
bash .claude/skills/ponytail-poteto/fetch.sh ponytail
```

Read `skills/ponytail/SKILL.md` in the printed folder and follow it. For another Ponytail skill, such as the
`ponytail-review` step of `/pre-pr-review`, read `skills/<name>/SKILL.md` there.

## Poteto Mode

Only when a person asks for it.

```bash
bash .claude/skills/ponytail-poteto/fetch.sh cursor-plugins
```

In the printed folder, read `harness/pstack/claude-code/skills/poteto-mode/SKILL.md` and follow it, with its
Claude Code adapter `docs/harness/claude-code.md`. There are no `pstack:` subagent types here, so for one
spawn `general-purpose` and give it the path of its file in `agents/`.

## Limits

- Only the skill text is loaded. Ponytail's hooks do not run, so nothing turns it on by itself.
- Do not run `setup-pstack`: it writes to `~/.claude/rules/`.
- Skip a step that installs packages or needs a plugin that is missing, and say so.
- This repository's rules win: see "Ponytail and Poteto Mode" in [CLAUDE.md](../../../CLAUDE.md).
