"""Import this folder's tools and agents into the active watsonx Orchestrate environment,
with your initials appended to names so several people can share one environment.

You normally run this through the wrapper scripts, which ask for your initials:
    import.sh / import.ps1                   import everything (asks about Slack and the lab inbox)
    set_credentials.sh / set_credentials.ps1 only set or change the Slack credentials later

It can also be run directly:
    python import_assets.py --initials sj                      # import everything
    python import_assets.py --initials sj --no-credentials     # import; skip the questions, keep existing connections
    python import_assets.py --initials sj --credentials-only   # only (re)set connection credentials
    python import_assets.py --initials sj --keep-credentials   # re-import code, leave saved credentials alone
    python import_assets.py --initials sj --lab-inbox me@gmail.com   # where the agents send demo emails (else asked)
    python import_assets.py --initials sj --agent order_placed_agent
    python import_assets.py --initials sj --google-connection google_ibm_184bdbd3   # if it can't pick one
    python import_assets.py --initials sj --dry-run            # write renamed copies, print commands, run nothing

What it does:
  1. Finds every tool in tools/*.py and every agent in agents/*.yaml.
  2. Writes copies to build/<initials>/:
       tool        get_store_account      -> get_store_account_sj
       connection  slack_webhook          -> slack_webhook_sj
       agent       order_placed_agent     -> order_placed_agent_sj ("Order Placed Agent (SJ)")
     and updates each agent's tool list and instructions to the renamed tools.
     Files marked "DO NOT CHANGE THIS FILE" are copied byte for byte and keep their tool and
     connection names.
     {{LAB_INBOX}} in agent instructions becomes the inbox that should receive the demo emails
     (asked for, or --lab-inbox), because the demo customers have fictional addresses.
  3. For tools that need a connection of their own (Slack), creates it, configures it for draft and
     live, and sets its credentials. If you skip the credentials, an existing connection is left as
     it is and a new one is set to "disabled".
     The Gmail tool instead uses the Google OAuth connection that already exists in your environment
     (google_ibm_<8 characters>, created when a Google tool is added from the Orchestrate catalog).
     The import finds it, configures it for draft and/or live ONLY where it has no configuration yet
     (an existing configuration and its credentials are never changed), and writes its app id into
     the tool. With no Google connection the Gmail tool is left out and the agents' instructions say
     NOT_AVAILABLE, so they skip the email.
  4. Runs `orchestrate tools import` for each tool file (with --app-id where needed), then
     `orchestrate agents import` for each agent.
The source files are never modified.
"""
from __future__ import annotations

import argparse
import ast
import getpass
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
TOOLS_DIR = ROOT / "tools"
AGENTS_DIR = ROOT / "agents"
CONNECTION_ENVS = ("draft", "live")
VERBATIM_MARKER = "DO NOT CHANGE THIS FILE"
LAB_INBOX_PLACEHOLDER = "{{LAB_INBOX}}"
DEFAULT_LAB_INBOX = "lab-inbox@stubs-lab.example"
NOT_AVAILABLE = "NOT_AVAILABLE"


# Connections that already exist in the environment and are shared, keyed by the placeholder app id in
# the tool source (GOOGLE_APP_ID = "google"). The import finds the real app id, configures the connection
# where it has no configuration, and writes the id into the tool. Never renamed with initials.
EXISTING_CONNECTIONS = {
    "google": {
        # The current Google OAuth connection from the catalog. The older google_key_value_ibm_... and
        # google_oauth2_auth_code_ibm_... ones ("deprecated" in the UI) don't match.
        "pattern": r"^google_ibm_[a-z0-9]+$",
        "kind": "oauth_auth_code_flow",
        "label": "Google (Gmail)",
        "missing": ("No Google connection (google_ibm_...) in this environment. Add a Google tool from the "
                    "Orchestrate catalog (for example Send email with Gmail) and sign in to Google, which creates "
                    "it, then run the import again. The agents are imported without email for now."),
    },
}


def parse_connections(output: str) -> list[dict] | None:
    """The connections in the JSON array that `orchestrate connections list -v` prints (one entry per
    app id and environment), or None if there is none."""
    start = output.find("[")
    if start < 0:
        return None
    try:
        conns, _ = json.JSONDecoder().raw_decode(output[start:])
    except ValueError:
        return None
    if not isinstance(conns, list):
        return None
    return [c for c in conns if isinstance(c, dict) and c.get("app_id")]


def list_connections() -> list[dict] | None:
    exe = shutil.which("orchestrate")
    if exe is None:
        return None
    try:
        result = subprocess.run([exe, "connections", "list", "-v"], capture_output=True, text=True,
                                encoding="utf-8", errors="replace", timeout=300)
    except (OSError, subprocess.SubprocessError):
        return None
    return parse_connections(result.stdout or "") if result.returncode == 0 else None


def matching_connections(base: str, conns: list[dict]) -> list[str]:
    """App ids of the connections that EXISTING_CONNECTIONS[base] stands for."""
    pattern = re.compile(EXISTING_CONNECTIONS[base]["pattern"])
    return sorted({c["app_id"] for c in conns if pattern.match(c["app_id"])})


def configured_envs(app_id: str, conns: list[dict]) -> set[str]:
    """Environments (draft, live) in which the connection already has a configuration."""
    return {c.get("environment") for c in conns if c["app_id"] == app_id and c.get("security_scheme")}


def resolve_existing_connection(base: str, chosen: str | None, conns: list[dict] | None) -> str | None:
    """The app id to use for an EXISTING_CONNECTIONS entry. conns=None: the list couldn't be read, so
    only an explicit choice is used. Exits if several match and none was chosen."""
    if conns is None:
        return chosen
    found = matching_connections(base, conns)
    if chosen:
        if chosen not in {c["app_id"] for c in conns}:
            sys.exit(f"No connection named {chosen} in this environment. Found: {', '.join(found) or 'none'}.")
        return chosen
    if len(found) > 1:
        sys.exit(f"Several {EXISTING_CONNECTIONS[base]['label']} connections: {', '.join(found)}. "
                 f"Pick one with --{base}-connection <app id>.")
    return found[0] if found else None


def configure_existing_connection(base: str, app_id: str, done: set[str], preference: str, dry_run: bool) -> None:
    """Configure draft and live where the connection has no configuration yet. An existing configuration is
    left alone: reconfiguring with a different type would delete its credentials."""
    for env in CONNECTION_ENVS:
        if env in done:
            print(f"  {env}: already configured, left as it is")
            continue
        run(["orchestrate", "connections", "configure", "-a", app_id, "--env", env, "--type", preference,
             "--kind", EXISTING_CONNECTIONS[base]["kind"]], dry_run)


# Credentials each connection of OUR tools needs, keyed by the app id used in the tool source.
# (The Google connection is not here: it already exists, see EXISTING_CONNECTIONS.)
CONNECTIONS = {
    "slack_webhook": {
        "kind": "key_value",
        "question": "Post sales rep alerts and late-order escalations to Slack? You need an incoming webhook URL (y/N): ",
        "help": "Create one at https://api.slack.com/messaging/webhooks (it starts with https://hooks.slack.com/).",
        "fields": [
            # key, prompt, secret, required prefix
            ("webhook_url", "Slack incoming webhook URL (input hidden): ", True, "https://hooks.slack.com/"),
        ],
        "disabled": {"webhook_url": "disabled"},
        "off": "rep alerts and escalations are logged, not posted to Slack",
    },
}
CONNECTION_CALLS = {"basic_auth", "key_value", "api_key_auth", "bearer_token", "oauth2_auth_code"}


def secret_keys(base: str) -> list[str]:
    return [key for key, _, secret, _ in CONNECTIONS[base]["fields"] if secret]


# ------------------------------------------------------------------------------ discovery
def is_verbatim(py_file: Path) -> bool:
    return VERBATIM_MARKER in py_file.read_text(encoding="utf-8")


def tool_functions(py_file: Path) -> dict[str, str]:
    """{function name: tool name} for functions decorated with @tool / @tool(...).
    The tool name is the decorator's name="..." if given, else the function name."""
    tree = ast.parse(py_file.read_text(encoding="utf-8"))
    found = {}
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef):
            continue
        for dec in node.decorator_list:
            target = dec.func if isinstance(dec, ast.Call) else dec
            if isinstance(target, ast.Name) and target.id == "tool":
                name = node.name
                if isinstance(dec, ast.Call):
                    for kw in dec.keywords:
                        if kw.arg == "name" and isinstance(kw.value, ast.Constant):
                            name = kw.value.value
                found[node.name] = name
    return found


def tool_names(py_file: Path) -> list[str]:
    return list(tool_functions(py_file).values())


def app_ids(py_file: Path) -> dict[str, str]:
    """Module-level constants like SLACK_APP_ID = "slack_webhook" -> {"SLACK_APP_ID": "slack_webhook"}."""
    tree = ast.parse(py_file.read_text(encoding="utf-8"))
    found = {}
    for node in tree.body:
        if (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
                and node.targets[0].id.endswith("_APP_ID") and isinstance(node.value, ast.Constant)
                and isinstance(node.value.value, str)):
            found[node.targets[0].id] = node.value.value
    return found


def literal_connections(py_file: Path) -> set[str]:
    """App ids passed as string literals, e.g. connections.basic_auth("gmail") -> {"gmail"}."""
    found = set()
    for node in ast.walk(ast.parse(py_file.read_text(encoding="utf-8"))):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in CONNECTION_CALLS
                and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
            found.add(node.args[0].value)
    return found


def connections_of(py_file: Path, initials: str, existing: dict[str, str | None] | None = None) -> dict[str, tuple[str, str | None]]:
    """{base app id: (app id to use, constant to rewrite or None)}.
    Connections named through a *_APP_ID constant in an editable file get the initials suffix, except
    EXISTING_CONNECTIONS, which get the real app id from `existing`; literal names and anything in a
    verbatim file keep their exact name."""
    existing = existing or {}
    out: dict[str, tuple[str, str | None]] = {}
    verbatim = is_verbatim(py_file)
    for const, base in app_ids(py_file).items():
        if verbatim:
            out[base] = (base, None)
        elif base in EXISTING_CONNECTIONS:
            out[base] = (existing.get(base) or base, const)
        else:
            out[base] = (f"{base}_{initials}", const)
    for base in literal_connections(py_file):
        out.setdefault(base, (base, None))
    return out


# ------------------------------------------------------------------------------ renaming
def rename_tools_in_source(source: str, renames: dict[str, str], app_id_renames: dict[str, str] | None = None) -> str:
    for old, new in renames.items():
        source = re.sub(rf"^(\s*)def {old}\(", rf"\1def {new}(", source, flags=re.M)
    for const, new_value in (app_id_renames or {}).items():
        source = re.sub(rf'^{const}\s*=\s*["\'][^"\']*["\']', f'{const} = "{new_value}"', source, flags=re.M)
    return source


class _LiteralDumper(yaml.SafeDumper):
    pass


def _str_presenter(dumper, data):
    style = "|" if "\n" in data else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", data, style=style)


_LiteralDumper.add_representer(str, _str_presenter)


def rename_agent(spec: dict, suffix: str, tool_renames: dict[str, str], agent_renames: dict[str, str],
                 lab_inbox: str | None = None) -> dict:
    """tool_renames may map a tool to NOT_AVAILABLE: it is dropped from the tool list, and the
    instructions name it NOT_AVAILABLE so the agent skips the step that needs it."""
    spec = dict(spec)
    spec["name"] = agent_renames[spec["name"]]
    spec["display_name"] = f"{spec.get('display_name', spec['name'])} ({suffix.upper()})"
    renamed = [tool_renames.get(t, t) for t in spec.get("tools", [])]
    spec["tools"] = [t for t in renamed if t != NOT_AVAILABLE]
    spec["collaborators"] = [agent_renames.get(c, c) for c in spec.get("collaborators", [])]
    text = spec.get("instructions", "")
    for old, new in tool_renames.items():
        text = re.sub(rf"\b{re.escape(old)}\b", new, text)
    if lab_inbox:
        text = text.replace(LAB_INBOX_PLACEHOLDER, lab_inbox)
    spec["instructions"] = text
    return spec


# ------------------------------------------------------------------------------ running commands
def _show(cmd: list[str], secrets: list[str]) -> str:
    shown = " ".join(cmd)
    for s in secrets:
        if s:
            shown = shown.replace(s, "****")
    return shown


def run(cmd: list[str], dry_run: bool, secrets: list[str] | None = None, allow_exists: bool = False) -> bool:
    """Runs one CLI command. With allow_exists, returns True if the resource already existed."""
    print("  $ " + _show(cmd, secrets or []))
    if dry_run:
        return False
    exe = shutil.which(cmd[0])
    if exe is None:
        sys.exit("The orchestrate CLI is not on your PATH. Install the ADK: pip install ibm-watsonx-orchestrate")
    if allow_exists:
        result = subprocess.run([exe, *cmd[1:]], capture_output=True, text=True)
        output = (result.stdout or "") + (result.stderr or "")
        if result.returncode != 0 and "already exists" in output:
            print("    (already exists, reusing it)")
            return True
        print(output.rstrip())
    else:
        result = subprocess.run([exe, *cmd[1:]])
    if result.returncode != 0:
        sys.exit(f"Command failed with exit code {result.returncode}. Nothing after it was run.")
    return False


# ------------------------------------------------------------------------------ connections
def ask_credentials(base_app_id: str, mode: str) -> tuple[dict[str, str], bool]:
    """mode: 'ask' or 'disabled'. Returns (values, enabled)."""
    spec = CONNECTIONS[base_app_id]
    values = dict(spec["disabled"])
    if mode == "disabled":
        return values, False
    if input(spec["question"]).strip().lower() not in ("y", "yes"):
        return values, False
    print("  " + spec["help"])
    for key, prompt, secret, prefix in spec["fields"]:
        raw = getpass.getpass("  " + prompt) if secret else input("  " + prompt)
        value = raw.replace(" ", "").strip() if secret else raw.strip()
        if not value:
            sys.exit(f"{key} is required to set up {base_app_id}. Run again, or answer N to skip.")
        if prefix and not value.startswith(prefix):
            sys.exit(f"{key} must start with {prefix}")
        values[key] = value
    return values, True


def setup_connection(app_id: str, kind: str, values: dict[str, str], secrets: list[str], dry_run: bool,
                     enabled: bool) -> None:
    existed = run(["orchestrate", "connections", "add", "-a", app_id], dry_run, allow_exists=True)
    if existed and not enabled:
        # Skipped credentials never overwrite a connection that is already there (it may be working).
        print("  Left the existing connection and its credentials as they are.")
        return
    if kind == "basic":
        cred_args = ["-u", values["username"], "-p", values["password"]]
    else:
        cred_args = [arg for k, v in values.items() for arg in ("-e", f"{k}={v}")]
    shown_secrets = [values[k] for k in secrets if values.get(k) and values[k] != "disabled"]
    for env in CONNECTION_ENVS:
        run(["orchestrate", "connections", "configure", "-a", app_id, "--env", env, "--type", "team", "--kind", kind], dry_run)
        run(["orchestrate", "connections", "set-credentials", "-a", app_id, "--env", env, *cred_args], dry_run, shown_secrets)


def resolve_lab_inbox(args, from_credentials: str | None) -> str:
    if args.lab_inbox:
        inbox = args.lab_inbox.strip()
    elif from_credentials:
        inbox = from_credentials
    elif args.dry_run or args.no_credentials:
        inbox = DEFAULT_LAB_INBOX
    else:
        inbox = input("Email address that should receive the agents' demo emails (your own inbox): ").strip() or DEFAULT_LAB_INBOX
    if "@" not in inbox:
        sys.exit(f"Not an email address: {inbox!r}")
    return inbox


# ------------------------------------------------------------------------------ main
def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--initials", help="2 to 4 letters, e.g. sj. Asked for if omitted.")
    parser.add_argument("--agent", action="append", help="Import only this agent (and only the tool files it uses). Repeatable.")
    parser.add_argument("--no-credentials", action="store_true",
                        help="Don't ask for credentials. Existing connections are left alone; new ones are disabled.")
    parser.add_argument("--credentials-only", action="store_true", help="Only create/update the connections and their credentials.")
    parser.add_argument("--keep-credentials", action="store_true",
                        help="Re-import tools and agents without touching existing connection credentials.")
    parser.add_argument("--lab-inbox", help="Address the agents send demo emails to (default: your Gmail address).")
    parser.add_argument("--google-connection", help="App id of the Google OAuth connection for the Gmail tool, e.g. "
                        "google_ibm_184bdbd3. Found automatically if there is only one.")
    parser.add_argument("--google-connection-type", choices=["team", "member"], default="team",
                        help="Used only if the Google connection still needs a draft/live configuration: team = one "
                        "Google sign-in for everyone (default, works for unattended trigger runs), member = each user signs in.")
    parser.add_argument("--dry-run", action="store_true", help="Write the copies and print the commands without running them.")
    args = parser.parse_args()

    initials = (args.initials or input("Your initials (2-4 letters): ")).strip().lower()
    if not re.fullmatch(r"[a-z]{2,4}", initials):
        sys.exit("Initials must be 2 to 4 letters, e.g. sj.")

    tool_files = {f: tool_functions(f) for f in sorted(TOOLS_DIR.glob("*.py"))}
    tool_files = {f: fns for f, fns in tool_files.items() if fns}
    all_tools = {name for fns in tool_files.values() for name in fns.values()}
    specs = {f: yaml.safe_load(f.read_text(encoding="utf-8")) for f in sorted(AGENTS_DIR.glob("*.yaml"))}

    if args.agent:
        wanted = set(args.agent)
        available = [s["name"] for s in specs.values()]
        missing = wanted - set(available)
        if missing:
            sys.exit(f"No agent named: {', '.join(sorted(missing))}. Agents: {', '.join(available)}")
        specs = {f: s for f, s in specs.items() if s["name"] in wanted}
        needed = {t for s in specs.values() for t in s.get("tools", [])}
        tool_files = {f: fns for f, fns in tool_files.items() if needed & set(fns.values())}

    unknown = {t for s in specs.values() for t in s.get("tools", [])} - all_tools
    if unknown:
        sys.exit(f"Agents use tools that are not defined in tools/: {', '.join(sorted(unknown))}")

    # Shared connections that already exist (Google): find them before anything is renamed.
    needed_existing = sorted({base for f in tool_files for base in app_ids(f).values() if base in EXISTING_CONNECTIONS})
    existing: dict[str, str | None] = {}
    existing_done: dict[str, set[str]] = {}
    unavailable: set[str] = set()  # tool names left out because their connection doesn't exist
    if needed_existing:
        env_conns = None
        if not args.dry_run:
            print("Looking up the shared connections in your environment (orchestrate connections list)...")
            env_conns = list_connections()
            if env_conns is None:
                print("Could not list the connections; using only --google-connection if given.")
        for base in needed_existing:
            chosen = getattr(args, f"{base}_connection", None)
            app_id = resolve_existing_connection(base, chosen, env_conns)
            if app_id is None and args.dry_run:
                app_id = f"{base}_ibm_xxxxxxxx"  # stand-in for the dry run
            existing[base] = app_id
            existing_done[base] = configured_envs(app_id, env_conns) if (app_id and env_conns) else set()
            if app_id is None:
                print(EXISTING_CONNECTIONS[base]["missing"])
                for f in [f for f in tool_files if base in app_ids(f).values()]:
                    unavailable.update(tool_files.pop(f).values())
            else:
                print(f"{EXISTING_CONNECTIONS[base]['label']} connection: {app_id}")
        print()

    verbatim = {f for f in tool_files if is_verbatim(f)}
    # Verbatim files keep their tool names; everything else gets the initials suffix.
    fn_renames = {f: ({} if f in verbatim else {fn: f"{fn}_{initials}" for fn in fns}) for f, fns in tool_files.items()}
    tool_renames = {fns[fn]: new for f, fns in tool_files.items() for fn, new in fn_renames[f].items()}
    tool_renames.update({name: NOT_AVAILABLE for name in unavailable})
    agent_renames = {s["name"]: f"{s['name']}_{initials}" for s in specs.values()}
    file_connections = {f: connections_of(f, initials, existing) for f in tool_files}
    for f, conns in file_connections.items():
        for base in conns:
            if base not in CONNECTIONS and base not in EXISTING_CONNECTIONS:
                sys.exit(f"{f.name} needs connection '{base}', but import_assets.py has no CONNECTIONS entry for it.")

    build = ROOT / "build" / initials
    shutil.rmtree(build, ignore_errors=True)  # no stale copies of tools that were renamed or deleted
    (build / "tools").mkdir(parents=True, exist_ok=True)
    (build / "agents").mkdir(parents=True, exist_ok=True)
    shutil.copyfile(TOOLS_DIR / "requirements.txt", build / "tools" / "requirements.txt")

    print(f"Initials: {initials}. Copies in {build.relative_to(ROOT)}\n")
    if not args.dry_run:
        print("Active Orchestrate environment:")
        run(["orchestrate", "env", "list"], False)
        print()

    # Connections first: a tool imported with --app-id needs its connection to exist.
    connections = {}
    for conns in file_connections.values():
        connections.update(conns)
    mode = "disabled" if (args.no_credentials or args.dry_run) else "ask"
    inbox_from_credentials = None
    for base, (app_id, _) in sorted(connections.items()):
        if base in EXISTING_CONNECTIONS:
            print(f"Connection {app_id} ({EXISTING_CONNECTIONS[base]['label']}, already in your environment; "
                  "its sign-in is not changed):")
            configure_existing_connection(base, app_id, existing_done.get(base, set()), args.google_connection_type,
                                          args.dry_run)
            print()
            continue
        spec = CONNECTIONS[base]
        print(f"Connection {app_id} ({spec['kind']}):")
        if args.keep_credentials and not args.credentials_only:
            run(["orchestrate", "connections", "add", "-a", app_id], args.dry_run, allow_exists=True)
            print("  Kept the existing credentials.\n")
            continue
        values, enabled = ask_credentials(base, mode)
        if enabled and spec.get("inbox_from"):
            inbox_from_credentials = values[spec["inbox_from"]]
        setup_connection(app_id, spec["kind"], values, secret_keys(base), args.dry_run, enabled)
        state = "Enabled" if enabled else f"Not set now (a new connection is disabled: {spec['off']})"
        print(f"  {state}. Change it later with set_credentials.sh / set_credentials.ps1.\n")
    if args.credentials_only:
        print("Credentials updated. Tools and agents were not re-imported.")
        if inbox_from_credentials:
            print("The agents still email the inbox chosen at import. To change it, re-import with "
                  f"--keep-credentials --lab-inbox {inbox_from_credentials}")
        return

    needs_inbox = any(LAB_INBOX_PLACEHOLDER in s.get("instructions", "") for s in specs.values())
    lab_inbox = resolve_lab_inbox(args, inbox_from_credentials) if needs_inbox else None
    if lab_inbox:
        print(f"Demo emails go to: {lab_inbox}\n")

    print("Tools:")
    for f, fns in tool_files.items():
        out = build / "tools" / f.name
        if f in verbatim:
            shutil.copyfile(f, out)  # byte for byte
            print(f"  {f.name} (copied unchanged): {', '.join(fns.values())}")
        else:
            id_renames = {const: app_id for app_id, const in file_connections[f].values() if const}
            out.write_text(rename_tools_in_source(f.read_text(encoding="utf-8"), fn_renames[f], id_renames), encoding="utf-8")
            print(f"  {f.name}: {', '.join(fn_renames[f].values())}")
        cmd = ["orchestrate", "tools", "import", "-k", "python", "-f", str(out), "-r", str(build / "tools" / "requirements.txt")]
        for app_id, _ in file_connections[f].values():
            cmd += ["--app-id", app_id]
        run(cmd, args.dry_run)

    print("\nAgents:")
    for f, spec in specs.items():
        out = build / "agents" / f.name
        renamed = rename_agent(spec, initials, tool_renames, agent_renames, lab_inbox)
        out.write_text(yaml.dump(renamed, Dumper=_LiteralDumper, sort_keys=False, allow_unicode=True, width=1000), encoding="utf-8")
        print(f"  {f.name}: {renamed['name']} ({renamed['display_name']})")
        run(["orchestrate", "agents", "import", "-f", str(out)], args.dry_run)

    print("\nDry run: nothing was imported." if args.dry_run else "\nDone. Open the Orchestrate UI to see the agents with your initials.")


if __name__ == "__main__":
    main()
