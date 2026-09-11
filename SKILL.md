---
name: skill-usage-counter
description: >-
  Measure which Claude Code (or Codex) skills actually get invoked. Installs a
  PostToolUse hook that records every Skill invocation, backfills counts from
  existing transcripts, and reports used vs never-invoked skills so you can
  archive dead weight. Use when the user asks which skills they use, wants to
  trim their skill library, or asks to measure skill usage.
---

# skill-usage-counter

Records real skill invocations and reports usage. Stores only skill name, count,
timestamps, and a salted hash of the project path. Never stores prompts, args,
file paths, or usernames.

## Commands
- `python3 scripts/counter.py backfill` - seed counts from `~/.claude/projects/*.jsonl`
- `python3 scripts/counter.py report` - top used + installed-but-never-invoked
- `python3 scripts/counter.py export` - emit a usage file for skill-audit
- `python3 scripts/counter.py record` - hook entrypoint (reads hook JSON on stdin)

## Live hook
Add the PostToolUse snippet from `examples/settings-hook-snippet.json` to
`~/.claude/settings.json` and copy `scripts/counter.py` to
`~/.claude/hooks/skill-usage-counter.py`.

Environment overrides: `SKILL_USAGE_FILE`, `SKILL_USAGE_PROJECTS`,
`SKILL_USAGE_SKILLS_DIR`, `SKILL_USAGE_SALT`.
