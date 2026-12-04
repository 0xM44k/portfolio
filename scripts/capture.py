#!/usr/bin/env python3
"""Run each tool on example data or this machine and save what it printed.

    python scripts/capture.py --tools ../tools

--tools is a folder holding one clone per tool. Output goes to content/evidence.json.
Nothing here is typed by hand: the site shows these lines and draws its 3D
mechanisms from the structured values beside them.
"""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ANSI = re.compile(r"\x1b\[[0-9;]*m")


def run(cmd, cwd, ok=(0,), env_extra=None, merge=False):
    env = dict(os.environ, PYTHONPATH="src" + os.pathsep + ".", NO_COLOR="1")
    env.update(env_extra or {})
    p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=180)
    if p.returncode not in ok:
        sys.exit(f"{' '.join(map(str, cmd))} exited {p.returncode}\n{p.stderr[-800:]}")
    return ANSI.sub("", p.stdout + (p.stderr if merge else "")), p.returncode


def py(module, *args):
    return [sys.executable, "-m", module, *map(str, args)]


def commit(repo):
    return run(["git", "rev-parse", "--short", "HEAD"], repo)[0].strip()


def published(repo):
    """True when the captured commit is on a remote default branch, so a link to it will keep resolving."""
    return bool(run(["git", "branch", "-r", "--list", "--contains", "HEAD", "origin/master", "origin/main"], repo)[0].strip())


def version(repo, name):
    if name == "tracecheck":
        path, pattern = repo / "cmd/tracecheck/main.go", r'^var Version = "([^"]+)"'
    else:
        path, pattern = repo / "pyproject.toml", r'^version = "([^"]+)"'
    found = re.search(pattern, path.read_text(encoding="utf-8"), re.M)
    if not found:
        sys.exit(f"{name}: no version found in {path.name}")
    return found[1]


def section(text, start, stop=None, limit=40):
    """Lines from the first line containing `start` up to (not including) `stop`."""
    lines = text.splitlines()
    first = next(i for i, line in enumerate(lines) if start in line)
    out = []
    for line in lines[first:]:
        if stop and out and stop in line:
            break
        out.append(line.rstrip())
        if len(out) >= limit:
            break
    while out and not out[-1]:
        out.pop()
    return out


def mcp_lantern(repo, tmp):
    cfg = "examples/risky.mcp.json"
    text, code = run(py("mcp_lantern", cfg), repo)
    data = json.loads(run(py("mcp_lantern", cfg, "--format", "json"), repo)[0])
    return {
        "command": [f"mcp-lantern {cfg}"],
        "output": section(text, "Flows (", "Findings ("),
        "exit": code,
        "note": "The example configuration shipped with the tool.",
        "data": {
            "servers": [{"id": s["id"], "caps": s["caps"]} for s in data["servers"]],
            "trifecta": data["flows"][0]["roles"],
            "remove": data["smallest_fix_high"]["remove"],
        },
    }


def ramnesia(repo, tmp):
    dump = tmp / "sample_dump.bin"
    run([sys.executable, "samples/make_sample.py", dump], repo)
    text, code = run(py("ramnesia.cli", "timeline", dump, "--quiet"), repo)
    data = json.loads(run(py("ramnesia.cli", "timeline", dump, "--quiet", "--json", "-"), repo)[0])
    turns = []
    for line_a, line_b in zip(text.splitlines(), text.splitlines()[1:]):
        m = re.match(r"#(\d+)\s+(\w+) \| ([\w-]+)\s+0x([0-9a-f]+) \[(\w+)\]", line_a)
        if m:
            turns.append({"role": m[2], "kind": m[3], "offset": int(m[4], 16), "text": line_b.strip()})
    if not turns:
        sys.exit("ramnesia: no turns parsed")
    return {
        "command": ["python samples/make_sample.py sample_dump.bin", "ramnesia timeline sample_dump.bin"],
        "output": section(text, "reconstructed", limit=40),
        "exit": code,
        "note": "A synthetic dump built by the tool's own sample script. It holds no real data.",
        "data": {"size": dump.stat().st_size, "turns": turns, "json_keys": sorted(data) if isinstance(data, dict) else []},
    }


def ruleglass(repo, tmp):
    rules_file = "examples/web-host.rules"
    args = ["trace", rules_file, "--proto", "tcp", "--src", "203.0.113.9", "--dst", "10.0.0.5",
            "--dport", "8080", "--state", "NEW", "--in", "eth0"]
    text, code = run(py("ruleglass", *args), repo, ok=(0, 1, 2, 3))
    rules = []
    for n, line in enumerate((repo / rules_file).read_text().splitlines(), 1):
        if line.startswith("-A "):
            rules.append({"line": n, "text": line, "chain": line.split()[1], "target": line.split()[-1]})
    hit = next((r["line"] for r in rules if "--dport 8080" in r["text"]), None)
    if hit is None or "UNCERTAIN" not in text:
        sys.exit("ruleglass: expected an uncertain 8080 trace")
    return {
        "command": ["ruleglass " + " ".join(args)],
        "output": section(text, "UNCERTAIN", limit=18),
        "exit": code,
        "note": "The example ruleset shipped with the tool (a fictional host).",
        "data": {"rules": rules, "uncertainLine": hit},
    }


def scopekeeper(repo, tmp):
    scope = json.loads((repo / "examples/engagement.json").read_text())
    today = dt.datetime.now(dt.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    scope["window"] = {"start": today.strftime("%Y-%m-%dT%H:%M:%SZ"),
                       "end": (today + dt.timedelta(days=4)).strftime("%Y-%m-%dT%H:%M:%SZ")}
    sfile, log = tmp / "engagement.json", tmp / "log.jsonl"
    sfile.write_text(json.dumps(scope))
    targets = ["app.example.com", "payments.example.com", "10.10.0.7", "10.10.0.1", "8.8.8.8"]
    text, code = run(py("scopekeeper", "check", sfile, *targets, "--log", log, "--actor", "demo"), repo, ok=(0, 1))
    base = ["--log", log, "--actor", "demo"]
    run(py("scopekeeper", "run", sfile, *base, "--", "true", "app.example.com"), repo)
    refused, _ = run(py("scopekeeper", "run", sfile, *base, "--", "true", "payments.example.com"), repo, ok=(3,), merge=True)
    entries = len(log.read_text().splitlines())
    good, _ = run(py("scopekeeper", "verify", log), repo)
    lines = log.read_text().splitlines()
    if entries < 3 or "demo" not in lines[1]:
        sys.exit("scopekeeper: cannot tamper with the demo log")
    lines[1] = lines[1].replace("demo", "someone-else", 1)
    log.write_text("\n".join(lines) + "\n")
    bad, bad_code = run(py("scopekeeper", "verify", log), repo, ok=(1,), merge=True)
    results = [{"state": m[1], "target": m[2]} for m in re.finditer(r"^(IN|OUT)\s+(\S+)", text, re.M)]
    return {
        "command": [f"scopekeeper check engagement.json {' '.join(targets)} --log log.jsonl",
                    "scopekeeper run engagement.json --log log.jsonl -- true payments.example.com",
                    "scopekeeper verify log.jsonl   # before and after editing one entry by hand"],
        "output": text.rstrip().splitlines() + [""] + refused.rstrip().splitlines()
        + [good.splitlines()[0]] + bad.rstrip().splitlines(),
        "exit": bad_code,
        "note": "The example scope file, with its dates moved to the capture week.",
        "data": {"results": results, "entries": entries, "intact": good.splitlines()[0], "tampered": bad.splitlines()[0]},
    }


def cryptoscan(repo, tmp):
    text, code = run(py("cryptoscan", "examples/demo-repo"), repo, ok=(0, 1))
    algos = [{"status": m[1], "name": m[2].strip(), "count": int(m[3]), "quantum": m[4]}
             for m in re.finditer(r"^(BROKEN|WEAK|OK)\s+(.+?)\s+x(\d+) in \d+ files\s+\[quantum: ([^\]]+)\]", text, re.M)]
    if not algos:
        sys.exit("cryptoscan: nothing parsed")
    summary = [line for line in text.splitlines() if line.startswith(("cryptoscan:", "Textual", "BROKEN", "WEAK", "OK"))]
    return {
        "command": ["cryptoscan examples/demo-repo"],
        "output": summary + [""] + section(text, "Broken or weak", limit=5),
        "exit": code,
        "note": "The demonstration folder shipped with the tool.",
        "data": {"algorithms": algos},
    }


def lockdiff(repo, tmp):
    old, new = "examples/old-lock.json", "examples/new-lock.json"
    text, code = run(py("lockdiff", old, new), repo, ok=(0, 1))

    def packages(path):
        d = json.loads((repo / path).read_text())
        return {k.replace("node_modules/", ""): v.get("version", "") for k, v in d.get("packages", {}).items() if k}

    findings = [{"severity": m[1], "rule": m[2], "package": m[3].replace("node_modules/", "")}
                for m in re.finditer(r"^(HIGH|MEDIUM|LOW)\s+(LD\d+) (\S+?):", text, re.M)]
    return {
        "command": [f"lockdiff {old} {new}"],
        "output": text.rstrip().splitlines(),
        "exit": code,
        "note": "Two example lockfiles shipped with the tool.",
        "data": {"old": packages(old), "new": packages(new), "findings": findings},
    }


def tabletop(repo, tmp):
    args = ["generate", "examples/acme.json", "--scenario", "secret-leak", "--seed", "1"]
    text, code = run(py("tabletop", *args, "--format", "md"), repo)
    data = json.loads(run(py("tabletop", *args, "--format", "json"), repo)[0])
    return {
        "command": ["tabletop " + " ".join(args) + " --format md"],
        "output": section(text, "# Tabletop exercise", "## Roles", limit=14) + [""]
        + section(text, "## Inject 1", "Notes:", limit=10),
        "exit": code,
        "note": "The fictional company model shipped with the tool.",
        "data": {"roles": data["roles"], "injects": [{"t": i["t"], "title": i["title"]} for i in data["injects"]]},
    }


def tracecheck(repo, tmp):
    binary = os.environ.get("TRACECHECK_BIN")
    if not binary:
        binary = str(tmp / "tracecheck")
        run(["go", "build", "-o", binary, "./cmd/tracecheck"], repo)
    text, code = run([binary, "inspect"], repo)
    found = re.findall(r"^\s+expected-(\S+)\s+(T[\d.]+)\s+(\S+)", text, re.M)
    if any(state not in ("blind", "seen") for state, _, _ in found):
        sys.exit("tracecheck: a prediction other than blind or seen; the scene cannot draw it yet")
    rows = [{"technique": t, "check": c, "blind": state == "blind"} for state, t, c in found]
    if not any(r["blind"] for r in rows):
        sys.exit("tracecheck: this host predicts no blind spots; update the note before publishing")
    lines = [line.rstrip() for line in text.splitlines() if not line.startswith("note:")]
    # the note beside the output must match the machine it came from
    # "daemon pid: 0" means nothing is attached, whatever the printed reason is
    state = re.search(r"kernel audit enabled: (\d+), daemon pid: (\d+)", text)
    if state and state[1] == "0" and state[2] == "0":
        why = "where kernel auditing is off and no audit daemon is running"
    elif "no audit daemon is attached" in text or (state and state[2] == "0"):
        why = "with no audit daemon"
    elif state and "loaded audit rules: 0" in text:
        why = "with an audit daemon but no audit rules"
    else:
        sys.exit("tracecheck: unrecognised reason; read the output and word the note by hand")
    return {
        "command": ["tracecheck inspect"],
        "output": [re.sub(r"(\s{2,}\S+)\s{2,}(no audit|no rule|no loaded).*$", r"\1", line) for line in lines],
        "exit": code,
        "note": ("Run on a test machine " + why + ", so a check marked blind has nothing configured to record it. "
                 "The repeated reason column is trimmed."),
        "data": {"checks": rows},
    }


TOOLS = {"mcp-lantern": mcp_lantern, "ramnesia": ramnesia, "ruleglass": ruleglass, "scopekeeper": scopekeeper,
         "cryptoscan": cryptoscan, "lockdiff": lockdiff, "tabletop": tabletop, "tracecheck": tracecheck}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--tools", required=True, type=Path)
    args = ap.parse_args()
    result = {"captured": dt.datetime.now(dt.timezone.utc).date().isoformat(), "tools": {}}
    for name, fn in TOOLS.items():
        repo = (args.tools / name).resolve()
        with tempfile.TemporaryDirectory() as td:
            entry = fn(repo, Path(td))
            # Temporary paths are an artefact of capturing, not part of the output.
            entry["output"] = [line.replace(td + os.sep, "") for line in entry["output"]]
        if run(["git", "status", "--porcelain"], repo)[0].strip():
            sys.exit(f"{name}: uncommitted changes, so the output would not match the commit")
        entry["commit"] = commit(repo)
        entry["version"] = version(repo, name)
        entry["published"] = published(repo)
        result["tools"][name] = entry
        state = "on the default branch" if entry["published"] else "NOT on the default branch yet"
        print(f"captured {name} {entry['version']} @ {entry['commit']}, {state} ({len(entry['output'])} lines)")
    out = ROOT / "content" / "evidence.json"
    out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote", out.relative_to(ROOT))


if __name__ == "__main__":
    main()
