import json, os, subprocess, sys, tempfile, pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
CT = ROOT / "scripts" / "counter.py"

def run(args, stdin=None, env=None):
    e = dict(os.environ); e.update(env or {})
    return subprocess.run([sys.executable, str(CT), *args], input=stdin,
                          capture_output=True, text=True, env=e)

def test_record_and_report(tmp_path):
    data = tmp_path / "u.json"
    payload = json.dumps({"tool_name": "Skill", "tool_input": {"skill": "web-pentest"}, "cwd": "/x/y"})
    r = run(["--file", str(data), "record"], stdin=payload)
    assert r.returncode == 0
    d = json.loads(data.read_text())
    assert d["skills"]["web-pentest"]["count"] == 1
    # second invocation increments
    run(["--file", str(data), "record"], stdin=payload)
    d = json.loads(data.read_text())
    assert d["skills"]["web-pentest"]["count"] == 2

def test_record_ignores_non_skill(tmp_path):
    data = tmp_path / "u.json"
    run(["--file", str(data), "record"], stdin=json.dumps({"tool_name": "Bash"}))
    assert not data.exists() or json.loads(data.read_text())["skills"] == {}

def test_record_fails_open_on_garbage(tmp_path):
    data = tmp_path / "u.json"
    r = run(["--file", str(data), "record"], stdin="not json")
    assert r.returncode == 0

def test_backfill(tmp_path):
    proj = tmp_path / "projects" / "p1"; proj.mkdir(parents=True)
    (proj / "s.jsonl").write_text(
        '{"x":1,"name":"Skill","input":{"skill":"taint","args":"secret path /proj/a"}}\n'
        '{"name":"Skill","input":{"skill":"taint"}}\n'
        '{"name":"Bash","input":{"command":"ls"}}\n')
    data = tmp_path / "u.json"
    r = run(["--file", str(data), "backfill", "--projects", str(tmp_path / "projects")])
    assert r.returncode == 0
    d = json.loads(data.read_text())
    assert d["skills"]["taint"]["count"] == 2
    # privacy: no args/paths stored
    assert "foo" not in data.read_text()

def test_export(tmp_path):
    data = tmp_path / "u.json"
    run(["--file", str(data), "record"], stdin=json.dumps({"tool_name":"Skill","tool_input":{"skill":"recon"},"cwd":"/a"}))
    r = run(["--file", str(data), "export"])
    out = json.loads(r.stdout)
    assert out["skills"]["recon"]["count"] == 1
    assert "project_count" in out["skills"]["recon"]


def test_backfill_timestamps_and_report_sort(tmp_path):
    project = tmp_path / "projects"
    project.mkdir()
    skills = tmp_path / "skills"
    skills.mkdir()
    for name in ["alpha", "beta"]:
        (skills / name).mkdir()
    data = tmp_path / "counts.json"
    records = []
    for name, when in [("alpha", "2026-03-04T15:00:00+02:00"), ("beta", "2026-04-04T12:00:00Z"),
                       ("alpha", "2026-02-04T12:00:00Z")]:
        block = {"type": "tool_use", "input": {"args": "private text", "skill": name}, "name": "Skill"}
        records.append(json.dumps({"timestamp": when, "message": {"role": "assistant", "content": [block]}}))
    records.extend([json.dumps({"message": {"role": "user", "content": [block]}}), "broken"])
    (project / "history.jsonl").write_text("\n".join(records))
    r = run(["--file", str(data), "backfill", "--projects", str(project)])
    assert r.returncode == 0
    assert json.loads(r.stdout)["malformed_records"] == 1
    counts = json.loads(data.read_text())["skills"]
    assert counts["alpha"]["last_used"] == "2026-03-04T13:00:00+00:00"
    assert counts["alpha"]["first_used"] == "2026-02-04T12:00:00+00:00"
    assert counts["beta"]["count"] == 1
    assert "private text" not in data.read_text()
    report = ["--file", str(data), "report", "--skills-dir", str(skills)]
    recent = run(report + ["--sort", "recent"]).stdout
    frequent = run(report).stdout
    assert recent.index("beta") < recent.index("alpha")
    assert frequent.index("alpha") < frequent.index("beta")
    assert "2026-03-04" in recent


def test_empty_backfill_preserves_counts(tmp_path):
    data = tmp_path / "counts.json"
    run(["--file", str(data), "record"], stdin=json.dumps({"tool_name": "Skill", "tool_input": {"skill": "alpha"}}))
    before = data.read_bytes()
    for line in [None, "bad json", '{"name":"Other"}']:
        if line:
            (tmp_path / "history.jsonl").write_text(line)
        r = run(["--file", str(data), "backfill", "--projects", str(tmp_path)])
        assert r.returncode == 1 and "unchanged" in r.stderr
        assert data.read_bytes() == before
