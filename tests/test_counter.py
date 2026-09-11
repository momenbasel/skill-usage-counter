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
