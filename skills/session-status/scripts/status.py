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


# A delivery headline must stand alone. A passing test or example is not
# evidence of acceptance. Keep the vocabulary deliberately small.
ACCEPTED = re.compile(
    r"✅ +(?:S\d+(?:\.\d+)* +)?(?:实现验收通过|阶段验收通过|验收通过|任务已完成|任务完成)[。！!]?"
)
ATTENTION = ("decision", "blocked", "waiting", "paused", "review")


def stop_reason(data, explicit=None):
    if data.get("terminationReason") in ("ERROR", "MAX_INVOCATIONS", "MAX_TOKEN_BUDGET_EXCEEDED"):
        return "blocked", "termination"
    if explicit:
        return explicit, "explicit"
    if data.get("fullyIdle") is False:
        return "waiting", "background"
    text = data.get("last_assistant_message") or data.get("prompt_response") or ""
    lines = text.strip().splitlines()
    if not lines:
        return "review", "fallback"
    headline = re.sub(r"^#{1,6}\s+", "", lines[0]).replace("**", "").strip()
    # The last remaining-work section takes precedence over a delivery headline.
    tail = re.split(r"(?m)^\s*(?:#{1,6}\s+)?(?:\*\*)?📌 剩余任务(?:\*\*)?[^\n]*\n", text)
    if len(tail) > 1:
        for key in ATTENTION:
            if re.search(r"(?m)^\s*[-*]\s+(?:\*\*)?" + ICONS[key] + r"(?:\s|$)", tail[-1]):
                return key, "remaining"
    for key in ATTENTION:
        if headline.startswith(ICONS[key] + " "):
            return key, "headline"
    if ACCEPTED.fullmatch(headline):
        return "done", "acceptance"
    return "review", "fallback"


def stopped(data):
    return stop_reason(data)[0]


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
        if s.get("owner") != owner:
            s.pop("title_digest", None)
            s.pop("repair", None)
            s.pop("base", None)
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
            status, reason = stop_reason(data, s.get("explicit"))
            s.update(active=False, status=status, reason=reason)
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


def snapshot(call, handle, tab_id):
    data = call("list", "--include-visual-layouts")
    term, = [t for t in data["terminals"] if t["handle"] == handle]
    if not term["connected"] or term.get("orphaned") or term["tabId"] != tab_id or not term.get("incarnationId"):
        raise ValueError("unbound")
    layouts = [w for w in data["visualLayouts"] if w["worktreeId"] == term["worktreeId"]]
    tab, = tabs(layouts, tab_id)
    pane = tab["panes"]
    if any(pane.get(k) != term[k] for k in ("handle", "tabId", "leafId")):
        raise ValueError("shared tab")
    identity = digest([term["worktreeId"], term["incarnationId"], term["leafId"]])
    return identity, term, tab


def read(call, handle, tab_id):
    identity, term, tab = snapshot(call, handle, tab_id)
    return identity, tab["title"], term["title"]


def body(title):
    first, sep, rest = title.partition(" ")
    return rest if sep and first in ICONS.values() else title


# A frame-shaped string alone does not establish motion.
# Resetting a custom title can change "Terminal" to "Terminal 5".
DEFAULT_TITLE = re.compile(r"Terminal(?: [0-9]+)?")
FRAME = re.compile(r"[⠁-⣿] (.+)")


def inspect_titles(state, handle, tab_id, call):
    """Read CLI fields only. Do not persist titles or infer rendered UI state."""
    if state.get("status") not in ICONS or not state.get("title_digest"):
        return {"result": "unbound"}
    identity, term, tab = snapshot(call, handle, tab_id)
    if identity != state.get("identity"):
        return {"result": "binding_changed"}

    def check(value):
        if not isinstance(value, str) or not value:
            return "missing"
        if DEFAULT_TITLE.fullmatch(body(value)):
            return "default"
        if digest(body(value)) != state["title_digest"]:
            return "different_body"
        return "match" if value.startswith(ICONS[state["status"]] + " ") else "wrong_prefix"

    result = dict(status=state["status"], layout=check(tab["title"]),
                  pane=check(tab["panes"].get("title")), running=check(term["title"]),
                  agent="unavailable")
    try:
        agents = call("agent", "list")["agents"]
        agent, = [a for a in agents if a.get("kind") == "terminal"
                  and a.get("worktreeId") == term["worktreeId"]
                  and a.get("paneKey") == tab_id + ":" + term["leafId"]]
        result["agent"] = check(agent.get("title"))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
        pass
    return result


def observed(s, label, running):
    """Verify the two public title fields independently, including delayed reads."""
    def matches(value):
        return (isinstance(value, str) and value.startswith(ICONS[s["status"]] + " ")
                and digest(body(value)) == s.get("title_digest"))

    tab_ok, live_ok = matches(label), matches(running)
    if tab_ok and live_ok:
        return "verified"
    if tab_ok:
        return "layout_only"
    return "running_only" if live_ok else "unverified"


def display(s, handle, tab, call, *, initial=None):
    before = read(call, handle, tab)
    identity, label, running = before
    if s.get("identity", identity) != identity:
        return "binding_changed"
    legacy = s.pop("base", None)
    s["identity"] = identity
    if not isinstance(label, str) or not isinstance(running, str) or not running.strip():
        return "ambiguous_title"
    previous = s.get("title_digest") or legacy
    base, live = body(label), body(running)
    frame = FRAME.fullmatch(running)
    placeholder = DEFAULT_TITLE.fullmatch(base)
    if initial is not None:
        expected, title = initial
        # Only the current Hook owner may bootstrap a fresh default tab.
        if not DEFAULT_TITLE.fullmatch(expected) or label != expected or previous or s.get("bootstrap"):
            return "initial_title_conflict"
        if not (frame or DEFAULT_TITLE.fullmatch(running) or running == "codex"):
            return "ambiguous_title"
        base = title
    elif placeholder:
        # Orca can report the default layout even after a successful rename.
        # Never freeze that placeholder over a program's animation.
        if frame:
            candidate = body(frame[1].rsplit(" | ", 1)[0])
            if not previous or digest(candidate) != previous:
                return "ambiguous_title"
            base = candidate
        elif running.startswith("[ ! ] Action Required | "):
            # Never adopt a prompt banner as the user's title.
            candidate = body(running.removeprefix("[ ! ] Action Required | ").rsplit(" | ", 1)[0])
            if not previous or digest(candidate) != previous:
                return "ambiguous_title"
            base = candidate
        elif DEFAULT_TITLE.fullmatch(live):
            return "ambiguous_title"
        else:
            # A plain rename can follow a confirmed status title. Do not
            # adopt an initial shell title, path, or a program banner.
            if live == running and (not previous or " | " in live or "/" in live
                                    or live in ("bash", "zsh", "fish", "codex")):
                return "ambiguous_title"
            base = live
    elif live != base and not frame:
        # If the layout still shows our last write, do not restore it over
        # a newer terminal name. Without a baseline a conflict is ambiguous.
        if previous == digest(base) and running != live:
            base = live
        elif previous != digest(live):
            return "ambiguous_title"
    if DEFAULT_TITLE.fullmatch(base):
        return "ambiguous_title"
    if not base.strip() or len(base) > 196 or body(base) != base or any(ord(c) < 32 for c in base):
        return "unsupported_title"
    desired = ICONS[s["status"]] + " " + base
    # On remote hosts the layout may keep the original title indefinitely.
    # In particular, reverting to its original icon must update the live title.
    stamp = digest([identity, label, desired])
    # A matching running title alone does not confirm the tab. Only repair a
    # plain placeholder or an old status prefix on the same confirmed body.
    stale_prefix = label not in (base, desired) and body(label) == base
    repair = (running == desired and previous == digest(base)
              and (DEFAULT_TITLE.fullmatch(label) or stale_prefix)
              and s.get("repair") != stamp)
    if running == desired and not repair:
        s["title_digest"] = digest(base)
        return observed(s, label, running)
    if label == desired and (frame or live != base):
        # A program animation or unrelated title is not a stale status icon.
        return "layout_only"
    latest = read(call, handle, tab)
    if latest != before:
        next_frame = FRAME.fullmatch(latest[2] or "")
        if latest[:2] != before[:2] or not frame or not next_frame or frame[1] != next_frame[1]:
            return "changed_before_write"
    elif frame and placeholder and initial is None:
        # A static braille-prefixed name might be intentional.
        return "ambiguous_title"
    if initial is not None:
        # A lost receipt is not permission to repeat the write.
        s["bootstrap"] = True
    receipt = call("rename", "--terminal", handle, "--title", desired)["rename"]
    if (receipt["handle"], receipt["tabId"], receipt["title"]) != (handle, tab, desired):
        return "receipt_mismatch"
    s["rename_ack"] = True
    # A confirmed write must not be repeated merely because the layout lags.
    s["repair"] = stamp
    after, actual, running = read(call, handle, tab)
    if after != identity:
        return "binding_changed"
    if actual not in (label, desired):
        return "changed_after_write"
    if actual == desired or running == desired:
        s["title_digest"] = digest(base)
    return observed(s, actual, running)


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
    key = digest([handle, tab])
    path = directory / (key + ".json")
    if event == "show":
        # os.replace publishes complete snapshots. Reading should also work
        # in a sandbox where the status directory is read-only.
        old = json.loads(path.read_text()) if path.exists() else {}
        return {k: old.get(k) for k in ("status", "result", "active", "event", "reason", "at", "error", "rename_ack")}
    deadline = time.monotonic() + 2.5

    def call(*args):
        command = args if args == ("agent", "list") else ("terminal", *args)
        response = subprocess.run([cli, *command, "--json"], stdin=subprocess.DEVNULL,
                                  capture_output=True, timeout=max(0.01, deadline - time.monotonic()), check=True)
        reply = json.loads(response.stdout)
        if not reply["ok"]:
            raise ValueError("orca failed")
        return reply["result"]

    if event == "inspect":
        try:
            old = json.loads(path.read_text()) if path.exists() else {}
            return inspect_titles(old, handle, tab, call)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
            return {"result": "unavailable", "error": type(exc).__name__}

    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (directory / (key + ".lock")).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        old = json.loads(path.read_text()) if path.exists() else {}
        if event != "start" and client and old.get("client") != client:
            return "ignored"
        initial = None
        if event == "init-worker":
            sid = os.getenv("CODEX_THREAD_ID")
            if (not sid or old.get("client") != "codex" or old.get("owner") != digest(sid)
                    or not old.get("active") or not old.get("identity")
                    or old.get("status") != "working" or old.get("result") != "ambiguous_title"):
                return "initialization_not_allowed"
            initial = (data["expected_title"], data["title"])
            s = old.copy()
        else:
            s = transition(old, event, data, time.time())
        if s is None:
            return "ignored"
        if client:
            s["client"] = client
        if event != "stop":
            s["reason"] = "explicit" if event in ICONS else event
        s.update(event=event, at=int(time.time()), rename_ack=False)
        s.pop("error", None)
        try:
            s["result"] = display(s, handle, tab, call, initial=initial)
            # Some Orca builds publish the running title before visualLayouts.
            # Recheck once within the existing budget. Never rename on retry.
            if s["result"] in ("running_only", "layout_only") and s.get("title_digest") and deadline - time.monotonic() > 0.55:
                time.sleep(0.08)
                identity, label, live = read(call, handle, tab)
                if identity != s["identity"]:
                    s["result"] = "binding_changed"
                else:
                    s["result"] = observed(s, label, live)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError) as exc:
            s["error"] = type(exc).__name__
            s["result"] = "unavailable"
        with tempfile.NamedTemporaryFile("w", dir=directory, delete=False) as tmp:
            json.dump(s, tmp)
        os.replace(tmp.name, path)
        return s["result"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["hook", "show", "inspect", "init-worker", *ICONS])
    parser.add_argument("--client", choices=EVENTS)
    parser.add_argument("--expected-title")
    parser.add_argument("--title")
    args = parser.parse_args()
    if args.command == "init-worker":
        if not args.expected_title or not args.title or args.client:
            parser.error("init-worker requires --expected-title and --title only")
        try:
            result = invoke(None, args.command, vars(args))
        except OSError:
            result = "hook_state_io_error"
        print(json.dumps(result))
        return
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
