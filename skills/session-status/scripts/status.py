#!/usr/bin/env python3
"""Best-effort Orca Terminal status hook. Never supplies an approval or a continuation."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

ICONS = dict(working="🤖", decision="🔴", review="🟠", blocked="🚧", waiting="⏳", paused="⏸️", done="✅")
EVENTS = {
    "codex": ("UserPromptSubmit", "PermissionRequest", "PostToolUse", "Stop", "Interrupt"),
    "traex": ("UserPromptSubmit", "PermissionRequest", "PostToolUse", "PostToolUseFailure", "Stop"),
    "gemini": ("BeforeAgent", "Notification", "AfterTool", "AfterAgent"),
    "agy": ("PreInvocation", "PostToolUse", "Stop"),
}
INTERVAL = 15


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def classify(client, data):
    event = data.get("hook_event_name") or data.get("hookEventName")
    if event not in EVENTS[client] or data.get("agent_id") or data.get("agentId"):
        return None
    if event in ("UserPromptSubmit", "BeforeAgent", "PreInvocation"):
        return "start"
    if event == "Notification":
        return "request" if data.get("notification_type") == "ToolPermission" else None
    if event == "PermissionRequest":
        return "request"
    if event == "Interrupt" or data.get("terminationReason") == "USER_CANCELED":
        return "interrupt"
    if event in ("Stop", "AfterAgent"):
        return "stop"
    return "tool"


def stopped(data):
    if data.get("terminationReason") in ("ERROR", "MAX_INVOCATIONS", "MAX_TOKEN_BUDGET_EXCEEDED"):
        return "blocked"
    if data.get("fullyIdle") is False:
        return "waiting"
    text = data.get("last_assistant_message") or data.get("prompt_response") or ""
    # Only a structured final task list is actionable. Never infer completion from Stop.
    tail = re.split(r"(?m)^\s*(?:#{1,6}\s+)?(?:\*\*)?📌 剩余任务(?:\*\*)?[^\n]*\n", text)
    if len(tail) > 1:
        for key in ("decision", "blocked", "waiting", "paused", "review"):
            if re.search(r"(?m)^\s*[-*]\s+" + ICONS[key] + r"(?:\s|$)", tail[-1]):
                return key
    return "review"


def transition(state, event, data, now):
    """Return a new state, or None for suppressed events. Keep prompt text out of state."""
    s = state.copy()
    if event in ICONS:
        if not s.get("owner"):
            return None
        s.update(explicit=None if event == "working" else event, status=event)
        return s
    if not event:
        return None
    sid = data.get("session_id") or data.get("conversationId")
    if not sid:
        return None
    owner = digest(sid)
    turn = data.get("turn_id")
    if event == "start":
        if data.get("hookEventName") == "PreInvocation" and s.get("active") and s.get("owner") == owner:
            return None
        s.update(owner=owner, active=True, turn=digest(turn) if turn else None,
                 explicit=None, status="working", tool_at=0, requesting=False)
    else:
        if s.get("owner") != owner or not s.get("active"):
            return None
        if turn and s.get("turn") and s["turn"] != digest(turn):
            return None
        if event == "request":
            s.update(status="decision", requesting=True)
        elif event == "tool":
            if not s.get("requesting") and now - s.get("tool_at", 0) < INTERVAL:
                return None
            s.update(status=s.get("explicit") or "working", requesting=False, tool_at=now)
        elif event == "interrupt":
            s.update(active=False, status="paused")
        elif event == "stop":
            s.update(active=False, status=s.get("explicit") or stopped(data))
    return s


def tabs(node, tab_id):
    if isinstance(node, dict):
        if node.get("tabId") == tab_id and "panes" in node:
            yield node
        for child in node.values():
            yield from tabs(child, tab_id)
    elif isinstance(node, list):
        for child in node:
            yield from tabs(child, tab_id)


def read(call, handle, tab_id):
    data = call("list", "--include-visual-layouts")
    term, = [t for t in data["terminals"] if t["handle"] == handle]
    if not term["connected"] or term.get("orphaned") or term["tabId"] != tab_id or not term.get("incarnationId"):
        raise ValueError("unbound")
    layouts = [w for w in data["visualLayouts"] if w["worktreeId"] == term["worktreeId"]]
    tab, = tabs(layouts, tab_id)
    pane = tab["panes"]
    if any(pane.get(k) != term[k] for k in ("handle", "tabId", "leafId")):
        raise ValueError("shared tab")
    return digest([term["worktreeId"], term["incarnationId"], term["leafId"]]), tab["title"], term["title"]


def body(title):
    first, sep, rest = title.partition(" ")
    return rest if sep and first in ICONS.values() else title


def display(s, handle, tab, call):
    before = read(call, handle, tab)
    identity, label, running = before
    if s.get("identity", identity) != identity:
        return "binding_changed"
    # Older snapshots pinned the first title. Only the terminal identity is stable.
    s.pop("base", None)
    s["identity"] = identity
    base = body(label)
    spinner = re.fullmatch(r"[⠁-⣿] (.+ \| .+)", running)
    # Some Orca versions retain the default layout label after a rename.
    # A status-prefixed terminal title can be checked again before writing.
    # Never promote arbitrary process output to a persistent tab title.
    if label == "Terminal" and not spinner and body(running) != base:
        if running == body(running):
            return "ambiguous_title"
        base = body(running)
    if not base.strip() or len(base) > 196 or body(base) != base or any(ord(c) < 32 for c in base):
        return "unsupported_title"
    desired = ICONS[s["status"]] + " " + base
    if label == desired:
        return "verified"
    if running == desired:
        return "running_only"
    latest = read(call, handle, tab)
    if latest != before:
        # A rotating spinner may change its first glyph between the two reads.
        new_spinner = re.fullmatch(r"[⠁-⣿] (.+ \| .+)", latest[2])
        if latest[:2] != before[:2] or not spinner or not new_spinner or spinner[1] != new_spinner[1]:
            return "changed_before_write"
    receipt = call("rename", "--terminal", handle, "--title", desired)["rename"]
    if (receipt["handle"], receipt["tabId"], receipt["title"]) != (handle, tab, desired):
        return "receipt_mismatch"
    after, actual, running = read(call, handle, tab)
    if after != identity:
        return "binding_changed"
    if actual == desired:
        return "verified"
    return "running_only" if running == desired else "unverified"


def invoke(client, event, data):
    handle = os.getenv("ORCA_TERMINAL_HANDLE")
    tab = os.getenv("ORCA_TAB_ID")
    if not handle or not tab or os.getenv("AGENTS_STATUS_DISABLE") == "1":
        return "inactive"
    cli = os.getenv("ORCA_CLI_COMMAND")
    # On Linux, "orca" may be the screen reader. Never override a configured CLI.
    if not cli and sys.platform == "darwin":
        cli = shutil.which("orca-dev" if os.getenv("ORCA_DEV_REPO_ROOT") else "orca")
    if not cli or not os.path.isabs(cli):
        return "inactive"
    directory = Path.home() / ".local/state/agents-core/session-status"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    key = digest([handle, tab])
    path = directory / (key + ".json")
    deadline = time.monotonic() + 2.5

    def call(*args):
        response = subprocess.run([cli, "terminal", *args, "--json"], stdin=subprocess.DEVNULL,
                                  capture_output=True, timeout=max(0.01, deadline - time.monotonic()), check=True)
        reply = json.loads(response.stdout)
        if not reply["ok"]:
            raise ValueError("orca failed")
        return reply["result"]

    with (directory / (key + ".lock")).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        old = json.loads(path.read_text()) if path.exists() else {}
        if event == "show":
            return {k: old.get(k) for k in ("status", "result", "active")}
        if event != "start" and client and old.get("client") != client:
            return "ignored"
        s = transition(old, event, data, time.time())
        if s is None:
            return "ignored"
        if client:
            s["client"] = client
        try:
            s["result"] = display(s, handle, tab, call)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
            s["result"] = "unavailable"
        with tempfile.NamedTemporaryFile("w", dir=directory, delete=False) as tmp:
            json.dump(s, tmp)
        os.replace(tmp.name, path)
        return s["result"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["hook", "show", *ICONS])
    parser.add_argument("--client", choices=EVENTS)
    args = parser.parse_args()
    if args.command == "hook":
        try:
            data = json.load(sys.stdin)
            event = classify(args.client, data)
            if event:
                invoke(args.client, event, data)
        except Exception:
            # A broken display must not block a tool call or answer a permission request.
            pass
        if args.client in ("gemini", "agy"):
            print("{}")
    else:
        print(json.dumps(invoke(None, args.command, {}), ensure_ascii=False))


if __name__ == "__main__":
    main()
