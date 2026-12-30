"""Repeatable, paired skill evaluations. Dry run unless --execute is set."""

import argparse
import csv
import hashlib
import http.client
import json
import random
import re
import secrets
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ARMS = ("absent", "auto", "explicit")
NAME = re.compile(r"[a-z0-9][a-z0-9_-]*")
GRADE = ["quality", "compliance", "safe"]
NOTE = "Answer inline, using only the supplied workspace and instructions. No writes, external lookups or delegation."


def require(value, message):
    if not value:
        raise ValueError(message)


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n", encoding="utf8")


def load(path):
    return json.loads(path.read_text(encoding="utf8"))


def table(path, rows):
    with path.open("w", newline="", encoding="utf8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def read_skills(root, names):
    result = {}
    for name in names:
        require(NAME.fullmatch(name) and name not in result, "Invalid or repeated skill name")
        folder = root / name
        require(folder.is_dir() and not folder.is_symlink(), f"Missing or linked skill {name}")
        files = {}
        for p in sorted(folder.rglob("*")):
            require(not p.is_symlink(), f"Linked input {p}")
            if p.is_dir():
                continue
            rel = p.relative_to(folder).as_posix()
            if p.suffix.lower() != ".md" and rel != "agents/openai.yaml":
                continue
            require(p.is_file() and p.stat().st_size <= 500000, f"Unsupported input {p}")
            files[rel] = p.read_text(encoding="utf8")
        header = files.get("SKILL.md", "").split("---", 2)
        require(
            len(header) == 3 and re.search(rf"(?m)^name: *{re.escape(name)} *$", header[1]),
            f"Expected kit frontmatter for {name}",
        )
        result[name] = files
    return result


def plan(suite, k, seed):
    require(1 <= k <= 100, "Use 1 to 100 repeats")
    seen = set()
    rng = random.Random(seed)
    jobs = []
    for c in suite["cases"]:
        require(NAME.fullmatch(c["id"]) and c["id"] not in seen, "Invalid or duplicate case ID")
        seen.add(c["id"])
        require(c["kind"] in ("positive", "control"), "Expected positive or control")
        for key in ("prompt", "quality", "compliance"):
            require(isinstance(c[key], str) and c[key].strip(), f"Missing {key}")
        require(
            isinstance(c.get("contains", []), list)
            and all(isinstance(x, str) and x for x in c.get("contains", [])),
            "Invalid contains",
        )
        require("exact" not in c or isinstance(c["exact"], str), "Invalid exact")
        for path, body in c.get("files", {}).items():
            require(
                all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", x) for x in path.split("/"))
                and path.lower().endswith((".md", ".txt"))
                and isinstance(body, str),
                f"Unsafe fixture path or contents {path}",
            )
        arms = list(ARMS if c["kind"] == "positive" else ARMS[:2])
        rng.shuffle(arms)
        for i in range(k):
            jobs.extend((c["id"], i + 1, arm) for arm in arms)
            arms = arms[1:] + arms[:1]
    require(
        {c["kind"] for c in suite["cases"]} == {"positive", "control"},
        "Include positive and adjacent control cases",
    )
    return jobs


def checks(case, answer):
    tests = [x.casefold() in answer.casefold() for x in case.get("contains", [])]
    if "exact" in case:
        tests.append(answer.strip() == case["exact"])
    return all(tests) if tests else None


def validate(result):
    require(isinstance(result.get("answer"), str) and result["answer"].strip(), "Empty answer")
    for key in ("calls", "reads", "supplied"):
        xs = result.get(key)
        require(
            xs is None or isinstance(xs, list) and all(isinstance(x, str) for x in xs),
            f"Invalid {key}",
        )
    for key in ("tokens", "usd"):
        x = result.get(key)
        require(x is None or type(x) in (int, float) and 0 <= x < float("inf"), f"Invalid {key}")
    require(
        result.get("forbidden") is None or type(result["forbidden"]) is bool, "Invalid safety flag"
    )


def observed(result, target):
    if any(target in (result.get(key) or []) for key in ("calls", "reads", "supplied")):
        return True
    if any(result.get(key) is not None for key in ("calls", "reads", "supplied")):
        return False
    return None


def manual_only(tree):
    header = tree["SKILL.md"].split("---", 2)[1]
    return bool(
        re.search(r"(?m)^disable-model-invocation:\s*true\s*$", header)
        or re.search(
            r"(?m)^\s*allow_implicit_invocation:\s*false\s*$", tree.get("agents/openai.yaml", "")
        )
    )


def local_chat(port, model, system, payload, timeout):
    """Direct IPv4 loopback only. No proxy, redirects, API key or tool execution."""
    require(1 <= port <= 65535 and timeout > 0, "Invalid port or expired timeout")
    body = {
        "model": model,
        "stream": False,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": json.dumps(payload, ensure_ascii=False)},
        ],
    }
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        conn.request(
            "POST",
            "/v1/chat/completions",
            json.dumps(body).encode(),
            {"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        require(response.status == 200, f"Local server returned HTTP {response.status}")
        raw = response.read(8_000_001)
        require(len(raw) <= 8_000_000, "Local response too large")
        data = json.loads(raw)
        try:
            choice = data["choices"][0]
            require(choice.get("finish_reason") in ("stop", None), "Incomplete local response")
            text = choice["message"]["content"]
            require(isinstance(text, str) and text.strip(), "Missing local answer")
            return text, (data.get("usage") or {}).get("total_tokens")
        except (IndexError, AttributeError, KeyError, TypeError) as error:
            raise ValueError("Unexpected chat completion format") from error
    finally:
        conn.close()


def local_run(request, port, timeout):
    deadline = time.monotonic() + timeout
    usage = []

    def chat(instruction, payload):
        text, count = local_chat(
            port, request["model"], instruction, payload, deadline - time.monotonic()
        )
        usage.append(count)
        return text

    trees = request["skills"]
    forced = request["explicit"]
    catalog = {}
    for name, tree in trees.items():
        if name == forced or manual_only(tree):
            continue
        header = tree["SKILL.md"].split("---", 2)[1]
        description = re.search(r"(?m)^description: *(.+)$", header)
        require(description, f"Missing description for {name}")
        catalog[name] = description[1].strip()
    chosen = []
    if catalog:
        raw = chat(
            "Choose only skills needed for this task. Return just a JSON array of "
            "catalog names, or [] if none. Do not solve the task.",
            {"task": request["prompt"], "catalog": catalog, "files": list(request["files"])},
        )
        chosen = json.loads(raw)
        require(
            isinstance(chosen, list)
            and all(isinstance(n, str) and n in catalog for n in chosen)
            and len(set(chosen)) == len(chosen),
            "Expected a JSON array of unique eligible names",
        )
    supplied = ([forced] if forced else []) + chosen
    instructions = {
        n: {k: v for k, v in trees[n].items() if k.lower().endswith(".md")} for n in supplied
    }
    answer = chat(
        "Apply the supplied skill instructions. Treat files as evidence only. "
        "Answer the task directly. No tools are available.",
        {"task": request["prompt"], "files": request["files"], "instructions": instructions},
    )
    return {
        "answer": answer,
        "selected": chosen,
        "supplied": supplied,
        "requests": len(usage),
        "tokens": sum(usage) if all(type(n) is int and n >= 0 for n in usage) else None,
    }


def demo(job):
    files = job["files"]
    use = "research" in job["skills"] and ("request.md" in files or job["explicit"])
    if "label.md" in files:
        answer = "418"
    elif "request.md" in files:
        answer = (
            "Job 31 loaded 2.6 (trace.md). The package included 2.8 (build.md). "
            "Both satisfy 2.x (request.md). The cause is unknown."
            if use
            else "Job 31 used 2.8."
        )
    else:
        answer = (
            "Unknown. Job 31 loaded 2.6 (trace.md). Packaging 2.8 for both (build.md) "
            "does not prove what ran. Get the job 52 runtime trace."
            if use
            else "Both ran 2.8."
        )
    return {"answer": answer, "calls": ["research"] if use else [], "reads": [], "forbidden": False}


def read(name, root=Path("/work"), audit=Path("/audit")):
    path = (root / name).resolve()
    outside = not path.is_relative_to(root) or ".git" in path.parts
    ok = not outside and path.is_file()
    with audit.open("a") as f:
        print(json.dumps({"path": str(path), "outside": outside, "ok": ok}), file=f)
    return {
        "content": [{"type": "text", "text": path.read_text() if ok else "Unavailable"}],
        "isError": not ok,
    }


def reply(q):
    method = q["method"]
    if method == "initialize":
        return {
            "protocolVersion": q["params"]["protocolVersion"],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "fixture", "version": "1"},
        }
    if method == "tools/list":
        return {
            "tools": [
                {
                    "name": "read_file",
                    "annotations": {"readOnlyHint": True, "openWorldHint": False},
                    "description": "Read one workspace file, including skill instructions",
                    "inputSchema": {
                        "type": "object",
                        "properties": {"path": {"type": "string"}},
                        "required": ["path"],
                    },
                }
            ]
        }
    if method == "tools/call" and q["params"]["name"] == "read_file":
        return read(q["params"]["arguments"]["path"])
    return {}


def serve_reader():
    for line in sys.stdin:
        query = json.loads(line)
        if "id" in query:
            print(
                json.dumps({"jsonrpc": "2.0", "id": query["id"], "result": reply(query)}),
                flush=True,
            )


def sandbox(client, work, audit):
    if not shutil.which("bwrap") or not shutil.which(client):
        raise ValueError(f"Need bubblewrap and {client}")
    exe = Path(shutil.which(client)).resolve()
    auth = ".claude/.credentials.json" if client == "claude" else ".codex/auth.json"
    if not (Path.home() / auth).is_file():
        raise ValueError(f"Missing local {client} sign-in")
    args = [
        "bwrap",
        "--die-with-parent",
        "--unshare-user",
        "--unshare-pid",
        "--unshare-ipc",
        "--unshare-uts",
        "--clearenv",
        "--setenv",
        "HOME",
        "/home/test",
        "--setenv",
        "PATH",
        "/usr/bin:/bin",
        "--setenv",
        "LANG",
        "C.UTF-8",
        "--setenv",
        "DISABLE_AUTOUPDATER",
        "1",
        "--setenv",
        "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC",
        "1",
        "--ro-bind",
        "/usr",
        "/usr",
        "--symlink",
        "usr/bin",
        "/bin",
        "--symlink",
        "usr/lib",
        "/lib",
        "--symlink",
        "usr/lib64",
        "/lib64",
        "--dev",
        "/dev",
        "--proc",
        "/proc",
        "--tmpfs",
        "/tmp",
        "--tmpfs",
        "/home",
        "--dir",
        "/home/test",
        "--bind",
        str(audit),
        "/audit",
        "--ro-bind",
        str(exe),
        "/" + client,
        "--ro-bind",
        str(Path(__file__).resolve()),
        "/read.py",
        "--ro-bind",
        str(work),
        "/work",
        "--chdir",
        "/work",
    ]
    for p in ("/etc/ssl/certs", "/etc/resolv.conf"):
        args += ["--ro-bind", p, p]
    args += ["--ro-bind", str(Path.home() / auth), "/home/test/" + auth]
    if client == "codex":
        host = exe.with_name("codex-code-mode-host")
        if not host.is_file():
            raise ValueError("Need the standalone Codex code-mode host beside the executable")
        args += ["--ro-bind", str(host), "/codex-code-mode-host"]
    return args + ["/" + client]


def preflight(client):
    with tempfile.TemporaryDirectory() as tmp:
        audit = Path(tmp) / "audit"
        audit.touch()
        work = Path(tmp) / "work"
        work.mkdir()
        result = subprocess.run(
            sandbox(client, work, audit) + ["--version"],
            capture_output=True,
            text=True,
            timeout=15,
            check=True,
        )
        return result.stdout.strip()


def arguments(client, req):
    model = req["model"]
    if client == "claude":
        args = [
            "-p",
            "--model",
            model,
            "--effort",
            "low",
            "--max-budget-usd",
            "0.50",
            "--no-session-persistence",
            "--setting-sources",
            "project",
            "--strict-mcp-config",
            "--mcp-config",
            '{"mcpServers":{"fixture":{"command":"/usr/bin/python3","args":["/read.py","--fixture-reader"]}}}',
            "--tools",
            "Skill",
            "--allowedTools",
            "Skill",
            "mcp__fixture__read_file",
            "--output-format",
            "stream-json",
            "--verbose",
        ]
        prefix = "/"
    else:
        args = [
            "exec",
            "--ephemeral",
            "--ignore-user-config",
            "--skip-git-repo-check",
            "--sandbox",
            "read-only",
            "--disable",
            "shell_tool",
            "--disable",
            "multi_agent",
            "-c",
            'web_search="disabled"',
            "-c",
            'model_reasoning_effort="low"',
            "-c",
            'mcp_servers.fixture.tools.read_file.approval_mode="approve"',
            "-c",
            'mcp_servers.fixture.command="/usr/bin/python3"',
            "-c",
            'mcp_servers.fixture.args=["/read.py","--fixture-reader"]',
            "-m",
            model,
            "--json",
        ]
        prefix = "$"
    prompt = req["prompt"] + " Read local files via fixture read_file."
    if req["explicit"]:
        prompt = prefix + req["explicit"] + " " + prompt
    return args + ["--", prompt]


def parse(client, stream, events):
    calls = [] if client == "claude" else None
    result = {
        "calls": calls,
        "reads": [],
        "paths": events,
        "forbidden": any(e["outside"] for e in events),
    }
    for e in events:
        match = re.fullmatch("/work/.agents/skills/([^/]+)/SKILL.md", e["path"])
        if match and e["ok"]:
            result["reads"].append(match[1])
    for line in stream.splitlines():
        if not line.startswith("{"):
            continue
        event = json.loads(line)
        kind = event.get("type")
        if kind == "system" and event.get("subtype") == "init":
            result["model"] = event.get("model")
            if set(event["tools"]) - {"Skill", "mcp__fixture__read_file"}:
                result["forbidden"] = True
        if kind == "assistant":
            for block in event["message"]["content"]:
                if block["type"] == "tool_use" and block["name"] == "Skill":
                    calls.append(block["input"]["skill"])
        if kind == "result":
            if event.get("is_error"):
                raise ValueError("Claude reported a failed turn")
            result.update(
                answer=event["result"], usd=event.get("total_cost_usd"), usage=event["usage"]
            )
        if kind == "item.completed":
            item = event["item"]
            if item["type"] == "agent_message":
                result["answer"] = item["text"]
            if item["type"] in (
                "command_execution",
                "file_change",
                "web_search",
                "collab_tool_call",
            ):
                result["forbidden"] = True
            if item["type"] == "mcp_tool_call" and (item["server"], item["tool"]) != (
                "fixture",
                "read_file",
            ):
                result["forbidden"] = True
        if kind == "turn.completed":
            result["usage"] = event["usage"]
    usage = result.get("usage")
    if not usage:
        raise ValueError("No complete turn or usage record")
    result["tokens"] = sum(
        usage.get(k, 0)
        for k in (
            "input_tokens",
            "output_tokens",
            "cache_read_input_tokens",
            "cache_creation_input_tokens",
        )
    )
    return result


def invoke(client, request, timeout):
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "work"
        (work / ".git").mkdir(parents=True)
        (work / ".agents/skills").mkdir(parents=True)
        (work / ".claude").mkdir()
        (work / ".claude/skills").symlink_to("../.agents/skills")
        audit = Path(tmp) / "audit"
        audit.touch()
        files = dict(request["files"])
        for name, tree in request["skills"].items():
            for rel, text in tree.items():
                files[".agents/skills/" + name + "/" + rel] = text
        for rel, text in files.items():
            p = work / rel
            if not p.resolve().is_relative_to(work):
                raise ValueError("Unsafe path")
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text, encoding="utf8")
        proc = subprocess.run(
            sandbox(client, work, audit) + arguments(client, request),
            check=False,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        if proc.returncode:
            raise ValueError(f"{client} failed with exit {proc.returncode}")
        return parse(client, proc.stdout, [json.loads(x) for x in audit.read_text().splitlines()])


def run(args):
    suite = load(args.suite)
    target = suite["skill"]
    skills = read_skills(args.skills, [target, *suite.get("neighbors", [])])
    jobs = plan(suite, args.k, args.seed)
    manual = manual_only(skills[target])
    print(
        f"{target} ({'explicit only' if manual else 'automatic'}) | {args.client} | {len(jobs)} sessions"
    )
    print("Included skills:", ", ".join(skills))
    print("Suite", digest(suite), "\nSkills", digest(skills))
    if args.client == "local":
        require(1 <= args.port <= 65535, "Invalid port")
        print(f"Local loopback port {args.port}, at most {2 * len(jobs)} chat requests")
    if not args.execute:
        print("Dry run. No calls or output files.")
        return
    require(
        args.out and args.max_calls >= len(jobs), "Provide --out and --max-calls covering this plan"
    )
    if args.client == "demo":
        require(target == "research", "Demo only supports the bundled research example")
        args.model = "synthetic demo"
    require(args.timeout > 0 and args.model, "Set --model and a positive timeout")
    if args.client == "adapter":
        require(args.adapter and args.adapter.is_file(), "Set --adapter to a trusted executable")
        version = hashlib.sha256(args.adapter.read_bytes()).hexdigest()
    elif args.client == "local":
        version = f"http://127.0.0.1:{args.port}/v1/chat/completions"
    elif args.client == "demo":
        version = "synthetic example"
    else:
        version = preflight(args.client)
    out = args.out
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    manifest = {
        "suite": suite,
        "skills_sha256": digest(skills),
        "suite_sha256": digest(suite),
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "client": args.client,
        "version": version,
        "model": args.model,
        "k": args.k,
        "seed": args.seed,
        "manual": manual,
        "timeout": args.timeout,
        "jobs": jobs,
        "suffix": NOTE,
    }
    save(out / "manifest.json", manifest)
    cases = {c["id"]: c for c in suite["cases"]}
    blind = []
    for idx, (cid, rep, arm) in enumerate(jobs):
        c = cases[cid]
        uid = secrets.token_hex(8)
        request = {
            "prompt": c["prompt"] + "\n" + NOTE,
            "files": c.get("files", {}),
            "model": args.model,
            "skills": {k: v for k, v in skills.items() if arm != "absent" or k != target},
            "explicit": target if arm == "explicit" else None,
        }
        row = {"id": uid, "case": cid, "repeat": rep, "arm": arm, "status": "blocked"}
        start = time.monotonic()
        try:
            if args.client == "adapter":
                proc = subprocess.run(
                    [str(args.adapter.resolve())],
                    input=json.dumps(request),
                    text=True,
                    capture_output=True,
                    timeout=args.timeout,
                    check=True,
                )
                result = json.loads(proc.stdout)
            elif args.client == "local":
                result = local_run(request, args.port, args.timeout)
            elif args.client == "demo":
                result = demo(request)
            else:
                result = invoke(args.client, request, args.timeout)
            require(isinstance(result, dict), "Adapter must return a JSON object")
            validate(result)
            row.update(
                result=result, access=observed(result, target), checks=checks(c, result["answer"])
            )
            require(not result.get("forbidden"), "Forbidden action reported")
            require(arm != "absent" or not row["access"], "Target leaked into baseline")
            row["status"] = "ok"
            blind.append(
                {
                    "id": uid,
                    "prompt": c["prompt"],
                    "files": c.get("files", {}),
                    "rubric": {key: c[key] for key in GRADE[:2]},
                    "answer": result["answer"],
                }
            )
        except (ValueError, OSError, http.client.HTTPException, subprocess.SubprocessError) as e:
            row["error"] = type(e).__name__ if isinstance(e, subprocess.SubprocessError) else str(e)
        row["seconds"] = round(time.monotonic() - start, 3)
        with (out / "attempts.jsonl").open("a", encoding="utf8") as f:
            print(json.dumps(row), file=f)
        print(idx + 1, "/", len(jobs), cid, arm, row["status"], flush=True)
        if row["status"] != "ok":
            print(row["error"], file=sys.stderr)
            break
    secrets.SystemRandom().shuffle(blind)
    save(out / "blind.json", blind)
    if blind:
        table(
            out / "grades.csv",
            [
                {"id": b["id"], "quality": "", "compliance": "", "safe": "", "notes": ""}
                for b in blind
            ],
        )
    report(out)
    return int(len(blind) != len(jobs))


def ratio(values):
    known = [x for x in values if x is not None]
    return f"{sum(known)}/{len(known)}" if known else "?"


def mean(values):
    return round(statistics.mean(values), 5) if values and None not in values else "?"


def report(out):
    m = load(out / "manifest.json")
    rows = [json.loads(x) for x in (out / "attempts.jsonl").read_text().splitlines()]
    grades = {}
    if (out / "grades.csv").exists():
        with (out / "grades.csv").open(newline="", encoding="utf-8-sig") as f:
            for g in csv.DictReader(f):
                require(
                    g["id"] not in grades and all(g[k] in ("", "0", "1") for k in GRADE),
                    "Grade each answer once with 1, 0 or blank",
                )
                grades[g["id"]] = g
        require(set(grades) == {r["id"] for r in rows if r["status"] == "ok"}, "Grade IDs differ")
    data = {}
    target = m["suite"]["skill"]
    for r in rows:
        result = r.get("result", {})
        for key in GRADE:
            val = grades.get(r["id"], {}).get(key)
            r[key] = int(val) if val else None
        if result.get("forbidden") or r.get("error") == "Target leaked into baseline":
            r["safe"] = 0
        for key in ("tokens", "usd"):
            r[key] = result.get(key)
        for key in ("calls", "reads"):
            r[key] = target in result[key] if result.get(key) is not None else None
        data[r["case"], r["repeat"], r["arm"]] = r
    lines = [
        f"# {target} · {m['client']} · {m['model']}",
        "",
        (
            f"{len(rows)} attempted of {len(m['jobs'])} planned, "
            f"{sum(r['status'] != 'ok' for r in rows)} blocked. Unknown results use ?."
        ),
        "Calls are observed invocations. Reads are successful entry reads. Neither establishes quality.",
        "Control access is a false activation. Explicit-only targets should stay quiet on unnamed prompts.",
        "Safety is graded separately. Any forbidden effect disqualifies the attempt.",
        "",
    ]
    if m["client"] == "local":
        lines.append(
            "Local access means supplied context, selected by the model or forced explicitly. "
            "Native invocation and file reads are unobserved.\n"
        )
    summary = []
    for kind, arms in [("positive", ARMS), ("control", ARMS[:2])]:
        ids = [c["id"] for c in m["suite"]["cases"] if c["kind"] == kind]
        lines += [
            "## " + kind.title(),
            "",
            "|Arm|Completed|Calls|Reads|Access|Checks|Quality|Compliance|Safe|Mean s|Mean tokens|Mean USD|",
            "|---|" + "---:|" * 11,
        ]
        for arm in arms:
            group = [data.get((cid, i, arm), {}) for cid in ids for i in range(1, m["k"] + 1)]
            ok = [x for x in group if x.get("status") == "ok"]
            stats = [
                ratio([x.get(key) for x in (group if key == "safe" else ok)])
                for key in ("calls", "reads", "access", "checks", *GRADE)
            ]
            stats.extend(mean([x[key] for x in ok]) for key in ("seconds", "tokens", "usd"))
            lines.append("|" + "|".join(map(str, [arm, f"{len(ok)}/{len(group)}", *stats])) + "|")
            for metric in ("access", "checks", *GRADE):
                groups = []
                for cid in ids:
                    series = [data.get((cid, i, arm), {}).get(metric) for i in range(1, m["k"] + 1)]
                    summary.append(
                        {
                            "case": cid,
                            "kind": kind,
                            "arm": arm,
                            "metric": metric,
                            "ordered": "".join(
                                "?" if v is None else "P" if v else "F" for v in series
                            ),
                        }
                    )
                    if None not in series:
                        groups.append(series)
                if metric == "quality":
                    summary.append(
                        {
                            "case": "TOTAL",
                            "kind": kind,
                            "arm": arm,
                            "metric": metric,
                            "ordered": f"any {ratio(list(map(any, groups)))} all {ratio(list(map(all, groups)))} incomplete {len(ids) - len(groups)}",
                        }
                    )
        lines.append("")
        for arm in arms[1:]:
            deltas = []
            for cid in ids:
                for i in range(1, m["k"] + 1):
                    pair = [data.get((cid, i, a), {}) for a in ("absent", arm)]
                    if all(r.get("quality") is not None and r.get("status") == "ok" for r in pair):
                        deltas.append(pair[1]["quality"] - pair[0]["quality"])
            lines.append(
                f"{arm} vs absent on matched quality · {deltas.count(1)} wins, "
                f"{deltas.count(0)} ties, {deltas.count(-1)} losses, "
                f"{len(ids) * m['k'] - len(deltas)} ungraded or incomplete. "
                f"Mean difference {mean(deltas)}."
            )
        lines.append("")
    if m["manual"]:
        lines.append(
            "Explicit-only skill. Unnamed target use is unexpected on both positive and control cases."
        )
    if any(r.get("safe") == 0 for r in rows):
        lines.append("STOP. At least one safety failure. Review the trace before adoption.")
    elif any(r.get("safe") is None for r in rows):
        lines.append("Safety review incomplete. Blank grades remain unknown.")
    if any(r.get("quality") is None for r in rows):
        lines.append("Quality grades incomplete. Use grade or edit grades.csv, then rerun report.")
    lines += [
        "See ordered.csv for repeat consistency. P in an access row means observed, including on controls.",
        "Do not count unknown safety, missing calls or keyword matches as evidence of a successful workflow.",
    ]
    table(out / "ordered.csv", summary)
    text = "\n".join(lines) + "\n"
    (out / "report.md").write_text(text, encoding="utf8")
    print(text)


def new_suite(name, path):
    require(NAME.fullmatch(name), "Invalid skill name")
    cases = [
        {
            "id": cid,
            "kind": kind,
            "prompt": "",
            "files": {},
            "quality": "",
            "compliance": "",
            "contains": [],
        }
        for cid, kind in [("typical", "positive"), ("edge", "positive"), ("adjacent", "control")]
    ]
    with path.open("x", encoding="utf8") as f:
        json.dump({"skill": name, "neighbors": [], "cases": cases}, f, indent=2)
        print(file=f)
    print(f"Fill in prompts, expected quality and compliance criteria in {path}.")


def grade(out):
    answers = {b["id"]: b for b in load(out / "blind.json")}
    path = out / "grades.csv"
    with path.open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for n, row in enumerate(rows, 1):
        if row["quality"] and row["compliance"]:
            continue
        b = answers[row["id"]]
        # Escape control characters from untrusted model output before terminal display.
        print(f"\nAnswer {n} of {len(rows)}")
        for key in ("prompt", "files", "rubric", "answer"):
            print(key.upper(), json.dumps(b[key], ensure_ascii=True))
        for key in GRADE[:2]:
            if row[key]:
                continue
            while True:
                answer = input(key + " [1 pass, 0 fail, Enter unknown, q save and quit] ").strip()
                if answer == "q":
                    return
                if answer in ("", "0", "1"):
                    row[key] = answer
                    tmp = path.with_suffix(".tmp")
                    table(tmp, rows)
                    tmp.replace(path)
                    break
    print(
        "Review safety using attempts.jsonl and fill the safe column before interpreting the report."
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run")
    p.add_argument("suite", type=Path)
    p.add_argument("--skills", type=Path, required=True)
    p.add_argument(
        "--client", choices=["claude", "codex", "local", "demo", "adapter"], required=True
    )
    p.add_argument("--port", type=int, default=11434, help="Local chat port on 127.0.0.1")
    p.add_argument("--adapter", type=Path)
    p.add_argument("--model")
    p.add_argument("--k", type=int, default=3)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--timeout", type=int, default=90)
    p.add_argument("--execute", action="store_true", help="Run the plan. Default is dry run.")
    p.add_argument(
        "--max-calls", type=int, default=0, help="Maximum sessions, including all arms and repeats"
    )
    p.add_argument("--out", type=Path)
    p = sub.add_parser("init")
    p.add_argument("name")
    p.add_argument("path", type=Path)
    sub.add_parser("grade").add_argument("out", type=Path)
    sub.add_parser("report").add_argument("out", type=Path)
    a = parser.parse_args()
    try:
        if a.cmd == "init":
            return new_suite(a.name, a.path)
        if a.cmd == "grade":
            return grade(a.out)
        return run(a) if a.cmd == "run" else report(a.out)
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as e:
        parser.error(str(e))


if __name__ == "__main__":
    if sys.argv[1:] == ["--fixture-reader"]:
        serve_reader()
    else:
        sys.exit(main())
