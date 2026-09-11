#!/usr/bin/env python3
"""skill-usage-counter: measure Claude Code / Codex skill invocations.

Privacy: stores only skill name, counts, timestamps, and a salted hash of the
project path. Never stores prompts, args, file paths, or usernames.
"""
from __future__ import annotations
import argparse, hashlib, json, os, re, sys, glob
from datetime import datetime, timezone

HOME = os.path.expanduser("~")
DEFAULT_DATA = os.environ.get("SKILL_USAGE_FILE", os.path.join(HOME, ".claude", "skill-usage.json"))
DEFAULT_PROJECTS = os.environ.get("SKILL_USAGE_PROJECTS", os.path.join(HOME, ".claude", "projects"))
DEFAULT_SKILLS = os.environ.get("SKILL_USAGE_SKILLS_DIR", os.path.join(HOME, ".claude", "skills"))
# salt kept local so project hashes are not correlatable across machines/repos
SALT = os.environ.get("SKILL_USAGE_SALT", "skill-usage-counter")

SKILL_RE = re.compile(r'"name"\s*:\s*"Skill"\s*,\s*"input"\s*:\s*\{[^}]*?"skill"\s*:\s*"([^"]+)"')

def _now() -> str:
    return datetime.now(timezone.utc).isoformat()

def _phash(path: str) -> str:
    return hashlib.sha1((SALT + "|" + (path or "")).encode()).hexdigest()[:8]

def load(path: str) -> dict:
    try:
        with open(path) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {"version": 1, "skills": {}}

def save(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2, sort_keys=True)
    os.replace(tmp, path)

def bump(data: dict, skill: str, when: str, project_hash: str | None) -> None:
    s = data["skills"].setdefault(skill, {"count": 0, "first_used": when, "last_used": when, "projects": []})
    s["count"] += 1
    s["last_used"] = when
    if when < s["first_used"]:
        s["first_used"] = when
    if project_hash and project_hash not in s["projects"]:
        s["projects"].append(project_hash)

def cmd_record(args) -> int:
    """Hook entrypoint. Reads a Claude Code hook JSON payload on stdin."""
    try:
        payload = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0  # never break the tool call
    if payload.get("tool_name") != "Skill":
        return 0
    skill = (payload.get("tool_input") or {}).get("skill")
    if not skill:
        return 0
    data = load(args.file)
    bump(data, skill, _now(), _phash(payload.get("cwd", "")))
    save(args.file, data)
    return 0

def cmd_backfill(args) -> int:
    data = load(args.file) if args.merge else {"version": 1, "skills": {}}
    files = glob.glob(os.path.join(args.projects, "*", "*.jsonl")) + glob.glob(os.path.join(args.projects, "*.jsonl"))
    total = 0
    for fp in files:
        ph = _phash(os.path.dirname(fp))
        try:
            with open(fp, errors="replace") as f:
                for line in f:
                    for skill in SKILL_RE.findall(line):
                        bump(data, skill, _now(), ph)
                        total += 1
        except OSError:
            continue
    save(args.file, data)
    print(json.dumps({"scanned_files": len(files), "invocations": total, "distinct_skills": len(data["skills"])}))
    return 0

def _installed(skills_dir: str) -> set[str]:
    try:
        return {n for n in os.listdir(skills_dir) if os.path.isdir(os.path.join(skills_dir, n)) or os.path.islink(os.path.join(skills_dir, n))}
    except OSError:
        return set()

def cmd_report(args) -> int:
    data = load(args.file)
    used = data["skills"]
    installed = _installed(args.skills_dir)
    rows = sorted(((v["count"], k, len(v.get("projects", []))) for k, v in used.items()), reverse=True)
    print(f"# Skill usage report ({_now()})")
    print(f"installed skills: {len(installed)}  | used skills: {len(used)}  | total invocations: {sum(v['count'] for v in used.values())}\n")
    print("## Top used")
    for c, k, p in rows[:args.top]:
        print(f"  {c:5d}  {k}  (projects: {p})")
    never = sorted(installed - set(used))
    print(f"\n## Installed but never invoked: {len(never)}")
    for k in never[:args.top]:
        print(f"  {k}")
    if len(never) > args.top:
        print(f"  ... and {len(never) - args.top} more")
    ghost = sorted(set(used) - installed)
    if ghost:
        print(f"\n## Invoked but not installed (removed/renamed): {len(ghost)}")
        for k in ghost[:args.top]:
            print(f"  {k}")
    return 0

def cmd_export(args) -> int:
    """Emit a --usage file compatible with skill-audit."""
    data = load(args.file)
    out = {"generated_at": _now(),
           "skills": {k: {"count": v["count"], "last_used": v["last_used"], "project_count": len(v.get("projects", []))}
                      for k, v in data["skills"].items()}}
    print(json.dumps(out, indent=2, sort_keys=True))
    return 0

def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="skill-usage", description="Measure Claude Code skill invocations.")
    p.add_argument("--file", default=DEFAULT_DATA, help="usage data file (default: ~/.claude/skill-usage.json)")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record", help="hook entrypoint; reads hook JSON on stdin")
    r.set_defaults(func=cmd_record)
    b = sub.add_parser("backfill", help="seed counts from existing transcripts")
    b.add_argument("--projects", default=DEFAULT_PROJECTS)
    b.add_argument("--merge", action="store_true", help="merge into existing data instead of resetting")
    b.set_defaults(func=cmd_backfill)
    rep = sub.add_parser("report", help="human-readable usage report")
    rep.add_argument("--skills-dir", default=DEFAULT_SKILLS)
    rep.add_argument("--top", type=int, default=25)
    rep.set_defaults(func=cmd_report)
    e = sub.add_parser("export", help="emit skill-audit-compatible --usage json")
    e.set_defaults(func=cmd_export)
    args = p.parse_args(argv)
    return args.func(args)

if __name__ == "__main__":
    raise SystemExit(main())
