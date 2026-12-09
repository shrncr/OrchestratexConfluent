"""Run the test payloads through the imported late order agent and validate the final JSON block.

Usually started through a wrapper:
    INITIALS=sj bash tests/late_order_cases/run_agent_cases.sh                              # macOS, Linux
    powershell -ExecutionPolicy Bypass -File tests/late_order_cases/run_agent_cases.ps1 sj  # Windows
or directly:
    python tests/late_order_cases/run_agent_cases.py --initials sj [tc1_expedite tc5_escalate_high ...]

INITIALS are the ones you imported with: the agent is late_order_resolution_agent_<initials> and the
suffix is stripped from tool names in the trace before they are compared with expected.json.

Env overrides: INITIALS, AGENT (full agent name), ORCHESTRATE (CLI command), OUT_DIR (raw outputs).

For each case it:
  1. runs `orchestrate chat ask -n <agent> -r <payload>` and saves the raw output to <OUT_DIR>/<case>.txt
  2. extracts the final JSON the same way a consumer should: the last ```json fenced block in
     the agent's answer, or failing that the last balanced {...}
  3. validates the six keys, enums, types and order_id, then compares with expected.json
  4. checks required / forbidden write tools from the "Called tool '<name>'" lines of the trace
     (skipped with a warning if the environment returns no trace)
Exit code is the number of failed cases (0 = all passed).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
KEYS = ["order_id", "status", "action", "credit_amount", "new_eta", "reasoning"]


def last_balanced_object(s: str):
    """Return the last balanced {...} substring that parses as JSON, or None."""
    candidates, depth, start, in_str, esc = [], 0, None, False, False
    for i, ch in enumerate(s):
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}" and depth > 0:
            depth -= 1
            if depth == 0:
                candidates.append(s[start:i + 1])
    for cand in reversed(candidates):
        try:
            return json.loads(cand)
        except json.JSONDecodeError:
            continue
    return None


def check_output(text: str, expected: dict, initials: str) -> tuple[dict | None, str | None, list[str], list[str], list[str]]:
    """Returns (result, source, called tools, warnings, errors) for one case's raw CLI output."""
    errors, warnings = [], []

    # Strip ANSI codes and the panel borders Rich draws around each line.
    text = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text)
    lines = [re.sub(r"^\s*[│┃|]\s?|\s?[│┃|]\s*$", "", ln).rstrip() for ln in text.splitlines()]
    clean = "\n".join(lines)

    # The agent's answer is the last panel (titled with the bot emoji); fall back to the whole text.
    marker = clean.rfind("\U0001F916")
    answer = clean[marker:] if marker != -1 else clean

    result, source = None, None
    fenced = re.findall(r"```json\s*(.*?)```", answer, flags=re.S | re.I)
    if fenced:
        try:
            result, source = json.loads(fenced[-1].strip()), "fenced"
        except json.JSONDecodeError as exc:
            warnings.append(f"last fenced block is not valid JSON ({exc}); trying balanced braces")
    if result is None:
        result = last_balanced_object(answer)
        source = "braces" if result is not None else None
        if result is not None:
            warnings.append("no valid ```json fence; parsed the last balanced {...} (format drift)")

    if not isinstance(result, dict):
        errors.append("UNPARSEABLE_AGENT_OUTPUT: no JSON object found in the agent answer")
    else:
        if set(result) != set(KEYS):
            errors.append(f"keys {sorted(result)} != {sorted(KEYS)}")
        elif list(result) != KEYS:
            warnings.append(f"key order {list(result)} differs from the template")
        if result.get("status") not in ("RESOLVED", "ESCALATED"):
            errors.append(f"bad status {result.get('status')!r}")
        if result.get("action") not in ("EXPEDITE", "NOTIFY_WITH_CREDIT", "NOTIFY_ONLY", "ESCALATE"):
            errors.append(f"bad action {result.get('action')!r}")
        if (result.get("status") == "ESCALATED") != (result.get("action") == "ESCALATE"):
            errors.append("status/action mismatch (ESCALATED iff ESCALATE)")
        credit = result.get("credit_amount")
        if not isinstance(credit, (int, float)) or isinstance(credit, bool):
            errors.append(f"credit_amount is not a number: {credit!r}")
        eta = result.get("new_eta")
        if eta is not None and not (isinstance(eta, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", eta)):
            errors.append(f"new_eta not in YYYY-MM-DDTHH:MM:SSZ: {eta!r}")
        reasoning = result.get("reasoning")
        if not isinstance(reasoning, str) or not reasoning.strip() or "\n" in reasoning:
            errors.append("reasoning must be a single non-empty line")

        exp = expected["result"]
        for key in ("order_id", "status", "action", "new_eta"):
            if result.get(key) != exp[key]:
                errors.append(f"{key}: got {result.get(key)!r}, expected {exp[key]!r}")
        if isinstance(credit, (int, float)) and abs(credit - exp["credit_amount"]) > 0.005:
            errors.append(f"credit_amount: got {credit}, expected {exp['credit_amount']:.2f}")

    # Tool calls from the reasoning trace.
    called = re.findall(r"Called tool '([A-Za-z0-9_]+)'", clean)
    suffix = f"_{initials}" if initials else ""
    if suffix:  # tools were imported as <name>_<initials>; compare by base name
        called = [n[: -len(suffix)] if n.endswith(suffix) else n for n in called]
    if not called:
        warnings.append("no tool calls found in the trace; required/forbidden tools not checked")
    else:
        for name in expected["required_tools"]:
            if name not in called:
                errors.append(f"required tool not called: {name}")
        for name in expected["forbidden_tools"]:
            if name in called:
                errors.append(f"forbidden tool called: {name}")
        dupes = sorted({n for n in called if n not in ("normalize_order_times",) and called.count(n) > 1})
        if dupes:
            warnings.append(f"tools called more than once: {dupes}")

    # The escalation recommendation is not printed in the trace, so this is a soft check on the
    # whole output (the reasoning sentence usually carries it).
    for needle in expected.get("trace_must_contain", []):
        if needle not in clean:
            warnings.append(f"{needle!r} not found anywhere in the output (check the recommendation by eye)")

    return result, source, called, warnings, errors


def orchestrate_command() -> list[str]:
    cmd = shlex.split(os.environ.get("ORCHESTRATE", "orchestrate"), posix=os.name != "nt")
    exe = shutil.which(cmd[0])
    if exe is None:
        sys.exit(f"{cmd[0]} is not on your PATH. Install the ADK: pip install ibm-watsonx-orchestrate")
    return [exe, *cmd[1:]]


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the late order test cases against the imported agent.")
    parser.add_argument("cases", nargs="*", help="Case names (payload file names without .json). Default: all.")
    parser.add_argument("--initials", default=os.environ.get("INITIALS", ""), help="The initials you imported with.")
    args = parser.parse_args()

    initials = args.initials.strip().lower()
    agent = os.environ.get("AGENT") or (f"late_order_resolution_agent_{initials}" if initials else "late_order_resolution_agent")
    out_dir = HERE / os.environ.get("OUT_DIR", "out")
    out_dir.mkdir(parents=True, exist_ok=True)
    expected_all = json.loads((HERE / "expected.json").read_text(encoding="utf-8"))
    cases = args.cases or sorted(p.stem for p in (HERE / "payloads").glob("*.json"))
    cli = orchestrate_command()

    # Rich renders the answer in a panel and wraps at the console width, which would split the JSON
    # line. A very wide console keeps it on one line; UTF-8 avoids emoji encoding errors on Windows.
    env = {**os.environ, "COLUMNS": os.environ.get("COLUMNS", "20000"), "PYTHONIOENCODING": "utf-8",
           "PYTHONUTF8": "1", "NO_COLOR": "1", "TERM": "dumb"}

    print(f"Agent: {agent}")
    failed = 0
    for case in cases:
        payload = HERE / "payloads" / f"{case}.json"
        if not payload.is_file() or case not in expected_all:
            print(f"FAIL {case}: payload or expected.json entry not found")
            failed += 1
            continue

        print(f"---- {case}")
        out = out_dir / f"{case}.txt"
        # Passed as an argument list (no shell), so the JSON's quotes survive on every OS.
        proc = subprocess.run([*cli, "chat", "ask", "-n", agent, "-r", payload.read_text(encoding="utf-8")],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env)
        out.write_bytes(proc.stdout)
        if proc.returncode != 0:
            print(f"  warning: orchestrate exited with {proc.returncode} (see {out})")

        text = proc.stdout.decode("utf-8", errors="replace")
        result, source, called, warnings, errors = check_output(text, expected_all[case], initials)
        print(f"  parsed: {json.dumps(result) if isinstance(result, dict) else None} [{source}]")
        if called:
            print(f"  tools:  {' -> '.join(called)}")
        for w in warnings:
            print(f"  warn:   {w}")
        for e in errors:
            print(f"  error:  {e}")
        print(f"  {'FAIL' if errors else 'PASS'} {case}")
        failed += bool(errors)

    print("====")
    print(f"{len(cases) - failed}/{len(cases)} cases passed; raw outputs in {out_dir}")
    return failed


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
