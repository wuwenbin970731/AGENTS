#!/usr/bin/env python3
"""Preview, install or remove user-level status hooks for a single client."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import shlex
import sys
import tempfile

SOURCE = Path(__file__).resolve().parents[1] / "skills/session-status/scripts/status.py"
EVENTS = runpy.run_path(str(SOURCE))["EVENTS"]
NAME = "agents-core-session-status"


def target(client):
    home = Path.home()
    return {
        "codex": Path(os.getenv("CODEX_HOME", home / ".codex")) / "hooks.json",
        "traex": Path(os.getenv("TRAECLI_HOME", home / ".trae/cli")) / "hooks.json",
        "gemini": home / ".gemini/settings.json",
        "agy": home / ".gemini/config/hooks.json",
    }[client]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def merge(config, client, command, remove):
    if not isinstance(config, dict):
        raise ValueError("expected a JSON object")
    agy = client == "agy"
    if agy:
        if NAME in config and not isinstance(config[NAME], dict):
            raise ValueError("conflicting hook group")
        group = config.get(NAME, {})
        if set(group) - set(EVENTS[client]) - {"enabled"}:
            raise ValueError("unknown entries in owned group")
    else:
        if remove and "hooks" not in config:
            return
        group = config.setdefault("hooks", {})
    if not isinstance(group, dict):
        raise ValueError("invalid hooks")
    for event in EVENTS[client]:
        if any(key.replace("_", "").lower() == event.lower() and key != event for key in group):
            raise ValueError("noncanonical event name: " + event)
        rows = group.get(event, [])
        if not isinstance(rows, list):
            raise ValueError("expected event handler list: " + event)
        direct = agy and event != "PostToolUse"
        handler = {"type": "command", "command": command, "timeout": 3000 if client == "gemini" else 3}
        entry = handler if direct else {"hooks": [handler]}
        if event in ("PostToolUse", "PostToolUseFailure", "PermissionRequest", "AfterTool", "Notification"):
            entry["matcher"] = ".*"
        # Only replace our standalone handler, preserving other hook indices and trust records.
        owned = []
        for index, row in enumerate(rows):
            hooks = [row] if direct else row.get("hooks", [])
            if any(h.get("command", "").startswith(NAME_PREFIX) for h in hooks):
                if len(hooks) != 1:
                    raise ValueError("mixed handler group")
                owned.append(index)
        if len(owned) > 1 or (agy and len(rows) != len(owned)):
            raise ValueError("ambiguous hook ownership")
        # Preserve deliberately empty event arrays across upgrade and uninstall.
        marker = NAME_PREFIX + "AGENTS_CORE_KEEP_EMPTY=1 "
        keep_empty = event in group and not rows
        if owned:
            previous = rows[owned[0]]
            previous = previous if direct else previous["hooks"][0]
            keep_empty = previous["command"].startswith(marker)
        if keep_empty:
            handler["command"] = marker + command.removeprefix(NAME_PREFIX)
        if owned:
            if remove:
                rows.pop(owned[0])
                if not rows and not keep_empty:
                    group.pop(event)
            else:
                rows[owned[0]] = entry
        elif not remove:
            group.setdefault(event, []).append(entry)
    if agy:
        if remove:
            config.pop(NAME, None)
        else:
            config[NAME] = group


NAME_PREFIX = "AGENTS_CORE_SESSION_STATUS=1 "


def atomic(path, data, mode=0o600):
    path.parent.mkdir(mode=0o700, exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
    os.chmod(tmp.name, mode)
    os.replace(tmp.name, path)


def install(client, remove=False, approve=None):
    path = target(client)
    if not path.is_absolute() or path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("expected a regular user configuration file")
    before = path.read_bytes() if path.exists() else None
    src = SOURCE.read_bytes()
    store = Path.home() / ".local/share/agents-core/session-status"
    script = store / sha(src) / "status.py"
    command = NAME_PREFIX + shlex.join([sys.executable, "-I", str(script), "hook", "--client", client])
    config = json.loads(before) if before is not None else {}
    original = json.dumps(config)
    merge(config, client, command, remove)
    changed = json.dumps(config) != original
    after = (json.dumps(config, ensure_ascii=False, indent=2) + "\n").encode() if changed else before
    if script.exists() and (script.is_symlink() or script.read_bytes() != src):
        raise ValueError("installed runtime changed")
    action = "remove" if remove else "install"
    if not changed and (remove or script.exists()):
        action = "unchanged"
    digest = sha(json.dumps([client, str(path), action, sha(src), sha(before) if before is not None else None,
                             sha(after) if after is not None else None]).encode())
    result = dict(client=client, action=action, events=EVENTS[client], plan_digest=digest, applied=False)
    if approve is None or action == "unchanged":
        return result
    if approve != digest:
        raise ValueError("inputs changed; preview again")
    if not remove and not script.exists():
        atomic(script, src, 0o600)
    if changed:
        if before is not None:
            backup = store / "backups" / (client + "-" + sha(before) + ".json")
            atomic(backup, before)
            result["backup"] = backup.name
        if path.is_symlink() or (path.read_bytes() if path.exists() else None) != before:
            raise ValueError("configuration changed during installation")
        atomic(path, after)
    if path.read_bytes() != after:
        raise ValueError("write verification failed")
    result["applied"] = True
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client", required=True, choices=EVENTS)
    parser.add_argument("--remove", action="store_true")
    parser.add_argument("--approve-plan", metavar="SHA256", help="apply this exact reviewed preview")
    args = parser.parse_args()
    try:
        print(json.dumps(install(args.client, args.remove, args.approve_plan)))
    except (ValueError, OSError, TypeError, AttributeError) as exc:
        parser.error(str(exc))
