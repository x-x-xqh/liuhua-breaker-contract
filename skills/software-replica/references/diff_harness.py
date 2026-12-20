#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Differential testing harness for software replica verification (step 8).

Compares an oracle program (original) against a clone on the same cases.

Usage:
  python diff_harness.py --oracle "target.exe {input}" --clone "python clone.py {input}" \
      --cases cases.jsonl --report 08_diff --report-md 08_diff/diff_report.md \
      --gen-boundary --seed 1337

Conventions:
  * each cases.jsonl line: {"id": "...", "input": <json value>, "note": "..."}
  * "{input}" in oracle/clone command is replaced by json.dumps(input) (shell-quoted
    via subprocess.argv list: use --arg-mode argv mode; default: json string appended
    to a quoted template executed by the shell).
  * --stdin: pass json.dumps(input) on stdin instead of replacing {input}.
  * exit code + stdout (masked, stripped) are compared. stderr is captured for info.

Provided as a template; adapt normalization masks to the target.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import string
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_MASKS = [
    r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(\.\d+)?Z?\b",  # iso time
    r"\b1[6-9]\d{11}\b",                                        # unix ms
    r"\b1[6-9]\d{8}\b",                                         # unix s
    r"\b[0-9a-fA-F]{8,16}\b",                                   # addresses / hashes
]


@dataclass
class Case:
    id: str
    input: Any
    note: str = ""


@dataclass
class Result:
    id: str
    ok: bool
    oracle_rc: int | None = None
    clone_rc: int | None = None
    oracle_out: str = ""
    clone_out: str = ""
    diff_kind: str = ""
    note: str = ""


def load_cases(path: Path) -> list[Case]:
    cases: list[Case] = []
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        obj = json.loads(line)
        cid = str(obj.get("id", f"c{i:04d}"))
        cases.append(Case(id=cid, input=obj.get("input"), note=str(obj.get("note", ""))))
    return cases


def normalize(s: str, masks: list[str]) -> str:
    for m in masks:
        s = re.sub(m, "<MASK>", s)
    return s.strip()


def run_cmd(template: str, input_value: Any, *, stdin: bool, timeout: float, env_extra: dict | None) -> tuple[int, str, str]:
    payload = json.dumps(input_value, ensure_ascii=False) if not isinstance(input_value, str) else input_value
    env = dict(os.environ)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("LC_ALL", "C.UTF-8")
    if env_extra:
        env.update(env_extra)
    if stdin:
        cmd = template.replace("{input}", "")
        p = subprocess.run(cmd, shell=True, input=payload, capture_output=True, text=True,
                           timeout=timeout, env=env, encoding="utf-8", errors="replace")
    else:
        quoted = "'" + payload.replace("'", "'\\''") + "'" if os.name != "nt" else '"' + payload.replace('"', '\\"') + '"'
        cmd = template.replace("{input}", quoted)
        p = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout,
                           env=env, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout, p.stderr


def compare_case(c: Case, args, masks) -> Result:
    try:
        o_rc, o_out, o_err = run_cmd(args.oracle, c.input, stdin=args.stdin, timeout=args.timeout, env_extra=dict(args.env or []))
        k_rc, k_out, k_err = run_cmd(args.clone, c.input, stdin=args.stdin, timeout=args.timeout, env_extra=dict(args.env or []))
    except subprocess.TimeoutExpired as e:
        return Result(id=c.id, ok=False, diff_kind=f"timeout: {e}", note=c.note)
    o_n = normalize(o_out, masks)
    k_n = normalize(k_out, masks)
    ok = (o_rc == k_rc) and (o_n == k_n)
    kind = ""
    if not ok:
        if o_rc != k_rc:
            kind = f"rc {o_rc} vs {k_rc}"
        else:
            kind = "stdout"
    return Result(id=c.id, ok=ok, oracle_rc=o_rc, clone_rc=k_rc, oracle_out=o_n, clone_out=k_n,
                  diff_kind=kind, note=c.note)


def gen_boundary_cases(args) -> list[Case]:
    """Generic boundary generator for string 'key'-like inputs and numeric inputs.

    Edit for your own input schema. Default emits string boundaries.
    """
    rng = random.Random(args.seed)
    out: list[Case] = []
    base = "A" * args.len_field
    out += [
        Case("b0001", {"key": ""}, "empty"),
        Case("b0002", {"key": base[: args.len_field - 1]}, "len-1"),
        Case("b0003", {"key": base}, "len"),
        Case("b0004", {"key": base + "A"}, "len+1"),
        Case("b0005", {"key": " " * args.len_field}, "spaces"),
        Case("b0006", {"key": "0" * args.len_field}, "zeros"),
        Case("b0007", {"key": "9" * (args.len_field + 10)}, "long"),
        Case("b0008", {"key": "卡密" * args.len_field}, "unicode"),
        Case("b0009", {"key": "\t" + base}, "tab"),
        Case("b0010", {"key": base[: args.len_field - 1] + "!"}, "symbol"),
        Case("b0011", {"key": "-1"}, "negative-like"),
        Case("b0012", {"key": "null"}, "null-like"),
    ]
    chars = string.ascii_letters + string.digits
    for i in range(args.random_cases):
        out.append(Case(f"r{i:04d}", {"key": "".join(rng.choice(chars) for _ in range(args.len_field))}, "random"))
    return out


def write_report(args, results: list[Result], total: int, mismatched: int) -> None:
    Path(args.report).mkdir(parents=True, exist_ok=True)
    (Path(args.report) / "diff_results.json").write_text(
        json.dumps([r.__dict__ for r in results], ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [
        "# 差分验收报告", "",
        f"- 生成时间：{time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"- oracle：`{args.oracle}`",
        f"- clone：`{args.clone}`",
        f"- 用例总数：{total}",
        f"- 差异条数：{mismatched}",
        f"- 结论：{'PASS — 差异为 0' if mismatched == 0 else 'FAIL — 存在差异'}",
        "",
    ]
    bad = [r for r in results if not r.ok]
    if bad:
        lines += ["## 差异明细（前 50 条）", "", "| id | kind | oracle rc | clone rc | oracle out | clone out |",
                  "|---|---|---|---|---|---|"]
        for r in bad[:50]:
            lines.append(f"| {r.id} | {r.diff_kind} | {r.oracle_rc} | {r.clone_rc} | "
                         f"`{r.oracle_out[:80]}` | `{r.clone_out[:80]}` |")
    Path(args.report_md).write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description="Differential testing harness (oracle vs clone)")
    ap.add_argument("--oracle", help="oracle command template (use {input})")
    ap.add_argument("--clone", help="clone command template (use {input})")
    ap.add_argument("--cases", nargs="*", default=[], help="cases.jsonl files")
    ap.add_argument("--stdin", action="store_true", help="pass input on stdin instead of {input}")
    ap.add_argument("--timeout", type=float, default=15.0)
    ap.add_argument("--env", nargs="*", help="extra env KEY=VAL")
    ap.add_argument("--mask", action="append", help="extra normalize regex")
    ap.add_argument("--report", default="diff_out")
    ap.add_argument("--report-md", default="diff_out/diff_report.md")
    ap.add_argument("--gen-boundary", action="store_true")
    ap.add_argument("--len-field", type=int, default=16)
    ap.add_argument("--random-cases", type=int, default=200)
    ap.add_argument("--seed", type=int, default=1337)
    ap.add_argument("--self-test", action="store_true", help="run built-in self test and exit")
    args = ap.parse_args()

    if args.self_test:
        return self_test()

    if not args.oracle or not args.clone:
        ap.error("--oracle and --clone are required")
    masks = DEFAULT_MASKS + (args.mask or [])
    cases: list[Case] = []
    for f in args.cases:
        cases += load_cases(Path(f))
    if args.gen_boundary:
        cases += gen_boundary_cases(args)
    if not cases:
        ap.error("no cases; provide --cases or --gen-boundary")

    results = [compare_case(c, args, masks) for c in cases]
    bad = [r for r in results if not r.ok]
    write_report(args, results, len(results), len(bad))
    print(f"total={len(results)} diff={len(bad)} report={args.report_md}")
    return 1 if bad else 0


def self_test() -> int:
    """Self test: two identical python commands must give 0 diff; a sabotaged clone must give diff."""
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        cases = td / "cases.jsonl"
        cases.write_text("\n".join([
            json.dumps({"id": "t1", "input": {"key": "ABCD-1234-5678"}}),
            json.dumps({"id": "t2", "input": {"key": ""}}),
            json.dumps({"id": "t3", "input": {"key": "x" * 16}}),
        ]), encoding="utf-8")
        clone = td / "clone.py"
        clone.write_text(
            "import sys,json,hashlib\n"
            "d=json.loads(sys.argv[1]); k=d.get('key','')\n"
            "print(json.dumps({'ok': len(k)==16 and (sum(ord(c) for c in k)%97)==0, 'len': len(k)}))\n",
            encoding="utf-8")
        py = sys.executable
        oracle = f'"{py}" "{clone}" {{input}}'
        good = run_self(oracle, oracle, cases, td)
        assert good == 0, f"identical commands should pass, got diff={good}"
        badclone = td / "badclone.py"
        badclone.write_text(
            "import sys,json\n"
            "d=json.loads(sys.argv[1]); k=d.get('key','')\n"
            "print(json.dumps({'ok': len(k)==16, 'len': len(k)}))\n",
            encoding="utf-8")
        bad = run_self(oracle, f'"{py}" "{badclone}" {{input}}', cases, td)
        assert bad > 0, "sabotaged clone must produce diff"
        print(f"self-test OK: identical=0 diff, sabotaged={bad} diff")
        return 0


def run_self(oracle: str, clone: str, cases: Path, td: Path) -> int:
    masks = DEFAULT_MASKS
    cs = load_cases(cases)
    args = argparse.Namespace(oracle=oracle, clone=clone, stdin=False, timeout=15.0, env=[])
    bad = 0
    for c in cs:
        r = compare_case(c, args, masks)
        if not r.ok:
            bad += 1
    return bad


if __name__ == "__main__":
    sys.exit(main())
