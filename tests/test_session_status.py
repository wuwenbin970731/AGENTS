import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


hook = load(ROOT / "skills/session-status/scripts/status.py")
installer = load(ROOT / "scripts/install_status_hooks.py")


class StatusTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        env = patch.dict(os.environ, {"HOME": tmp.name, "PATH": os.environ["PATH"]}, clear=True)
        env.start()
        self.addCleanup(env.stop)
        self.data = {"session_id": "demo", "turn_id": "turn"}
        self.state = hook.transition({}, "start", self.data, 100)

    def step(self, event, now=120, **kw):
        return hook.transition(self.state, event, dict(self.data, **kw), now)

    def test_event_contracts(self):
        for client in ("traex", "codex"):
            for raw, event in (("PermissionRequest", "request"), ("UserPromptSubmit", "start"),
                               ("Stop", "stop"), ("PostToolUse", "tool")):
                self.assertEqual(hook.classify(client, {"hook_event_name": raw}), event)
        self.assertEqual(hook.classify("codex", {"hook_event_name": "Interrupt"}), "interrupt")
        self.assertEqual(hook.classify("traex", {"hook_event_name": "PostToolUseFailure"}), "tool")
        self.assertIsNone(hook.classify("gemini", {"hook_event_name": "Notification"}))
        self.assertEqual(hook.classify("gemini", {"hook_event_name": "Notification",
                                                  "notification_type": "ToolPermission"}), "request")
        self.assertIsNone(hook.classify("codex", {"hook_event_name": "Stop", "agent_id": "child"}))

    def test_stop_is_not_done(self):
        for text in ("", "示例：🔴", "已完成", "✅ OK"):
            self.assertEqual(self.step("stop", last_assistant_message=text)["status"], "review")
        self.assertEqual(self.step("stop", last_assistant_message="📌 剩余任务\n- 🔴 确认")["status"], "decision")
        self.assertEqual(self.step("stop", prompt_response="**📌 剩余任务**\n- ⏳ 等待")["status"], "waiting")
        self.state = self.step("done")
        self.assertEqual(self.step("stop")["status"], "done")
        self.assertEqual(self.step("start")["status"], "working")
        self.assertEqual(self.step("interrupt")["status"], "paused")

    def test_agy_multiple_model_calls(self):
        data = {"conversationId": "demo", "hookEventName": "PreInvocation"}
        self.assertEqual(hook.classify("agy", data), "start")
        state = hook.transition({}, "start", data, 100)
        self.assertIsNone(hook.transition(state, "start", data, 120))
        self.assertEqual(hook.classify("agy", {"hookEventName": "Stop", "terminationReason": "USER_CANCELED"}), "interrupt")
        self.assertEqual(hook.stopped({"terminationReason": "ERROR"}), "blocked")
        self.assertEqual(hook.stopped({"fullyIdle": False}), "waiting")

    def test_throttle_and_late_events(self):
        self.state = self.step("tool")
        self.assertIsNone(self.step("tool", 121))
        self.state = self.step("request", 122)
        self.assertEqual(self.state["status"], "decision")
        self.assertEqual(self.step("tool", 123)["status"], "working")
        self.assertIsNone(self.step("stop", session_id="different"))
        self.assertIsNone(self.step("stop", turn_id="different"))
        self.state = self.step("stop")
        self.assertIsNone(self.step("tool", 140))

    def test_binding_recheck_and_title_protection(self):
        s = self.state
        title = "实验 A"
        original = ("i", title, title)
        with patch.object(hook, "read", side_effect=[original, ("other", title, title)]):
            self.assertEqual(hook.display(s, "h", "t", None), "changed_before_write")
        def rename(*args):
            self.assertEqual(args[-1], "🤖 实验 A")
            return {"rename": {"handle": "h", "tabId": "t", "title": args[-1]}}
        with patch.object(hook, "read", side_effect=[original, original, ("i", "🤖 实验 A", "🤖 实验 A")]):
            self.assertEqual(hook.display(s, "h", "t", rename), "verified")

    def test_follow_current_title_without_rebinding(self):
        self.state.update(identity="i", status="done")
        for label, running, expected in (
            ("人工修改", "人工修改", "✅ 人工修改"),
            ("🔴 DiffusionNFT · S5 · 评分", "🤖 旧标题", "✅ DiffusionNFT · S5 · 评分"),
            ("📚  实验 🤖 A ", "⠸ task | repo", "✅ 📚  实验 🤖 A "),
            ("Terminal", "🤖 实验 B", "✅ 实验 B"),
        ):
            self.state.pop("title_digest", None)
            self.state["base"] = hook.digest("旧标题")
            before = ("i", label, running)
            after = ("i", "Terminal" if label == "Terminal" else expected, expected)
            def rename(*args):
                self.assertEqual(args, ("rename", "--terminal", "h", "--title", expected))
                return {"rename": {"handle": "h", "tabId": "t", "title": expected}}
            with self.subTest(label=label), patch.object(hook, "read", side_effect=[before, before, after]):
                self.assertEqual(hook.display(self.state, "h", "t", rename),
                                 "running_only" if label == "Terminal" else "verified")
                self.assertNotIn("base", self.state)

    def test_no_write_on_race_or_uncertain_title(self):
        self.state["identity"] = "i"
        for reads, result in (
            ([("i", "实验 A", "实验 A"), ("i", "实验 B", "实验 B")], "changed_before_write"),
            ([("i", "Terminal", "🔴 A"), ("i", "Terminal", "🔴 B")], "changed_before_write"),
            ([("i", "Terminal", "shell output")], "ambiguous_title"),
            ([("i", "Terminal", "🤖 实验 B")], "running_only"),
            ([("i", "实验 B", "🤖 实验 B")], "running_only"),
            ([("i", "🤖 实验 B", "shell output")], "ambiguous_title"),
            ([("i", "✅ 旧标题", "🔴 新标题")], "ambiguous_title"),
            ([("other", "新标题", "新标题")], "binding_changed"),
        ):
            with self.subTest(reads=reads), patch.object(hook, "read", side_effect=reads):
                self.assertEqual(hook.display(self.state, "h", "t", None), result)

    def test_frames_do_not_overwrite_missing_or_unrelated_title(self):
        for running in (None, "", "⠹ task | repo", "⠹ task", "⠹ 固定标题", "Terminal", "bash", "/tmp/test"):
            self.state["title_digest"] = hook.digest("人工名称")
            with self.subTest(running=running), patch.object(hook, "read", return_value=("i", "Terminal", running)):
                self.assertEqual(hook.display(self.state, "h", "t", None), "ambiguous_title")
        self.state.pop("title_digest")
        with patch.object(hook, "read", return_value=("i", "Terminal", "⠹ task | repo")):
            self.assertEqual(hook.display(self.state, "h", "t", None), "ambiguous_title")

    def test_recover_only_confirmed_body_from_moving_frames(self):
        self.state.update(status="done", title_digest=hook.digest("task"))
        def rename(*args):
            self.assertEqual(args[-1], "✅ task")
            return {"rename": {"handle": "h", "tabId": "t", "title": args[-1]}}
        for suffix in ("task", "task | repo"):
            initial = ("i", "Terminal", "⠼ " + suffix)
            rotated = ("i", "Terminal", "⠦ " + suffix)
            with patch.object(hook, "read", side_effect=[initial, rotated, ("i", "Terminal", "✅ task")]):
                self.assertEqual(hook.display(self.state, "h", "t", rename), "running_only")
            for end, reason in ((initial, "ambiguous_title"), (("i", "Terminal", "⠦ other"), "changed_before_write"),
                                (("i", "Terminal", "人工标题"), "changed_before_write")):
                with patch.object(hook, "read", side_effect=[initial, end]):
                    self.assertEqual(hook.display(self.state, "h", "t", None), reason)
        self.assertNotIn("title_digest", self.step("start", session_id="other"))

    def test_manual_rename_and_stale_layout(self):
        self.state.update(status="done", title_digest=hook.digest("旧标题"))
        for label, running, expected in (("Terminal", "人工修改", "人工修改"),
                                         ("✅ 人工修改", "🔴 新标题", "新标题"),
                                         ("新标签", "🔴 新标题", "新标签")):
            before = ("i", label, running)
            wanted = "✅ " + expected
            def rename(*args):
                self.assertEqual(args[-1], wanted)
                return {"rename": {"handle": "h", "tabId": "t", "title": wanted}}
            with patch.object(hook, "read", side_effect=[before, before, ("i", label, wanted)]):
                self.assertEqual(hook.display(self.state, "h", "t", rename), "running_only")
                self.assertEqual(self.state["title_digest"], hook.digest(expected))
                self.assertNotIn(expected, json.dumps(self.state, ensure_ascii=False))

    def test_orca_numbered_placeholder_after_title_reset(self):
        self.state.update(status="done", title_digest=hook.digest("Probe"))
        def rename(*args):
            self.assertEqual(args[-1], "✅ Probe")
            return {"rename": {"handle": "h", "tabId": "t", "title": args[-1]}}
        for label in ("Terminal 5", "Terminal 12", "🤖 Terminal 5"):
            frames = [("i", label, x) for x in ("⠦ Probe | demo", "⠧ Probe | demo", "✅ Probe")]
            with patch.object(hook, "read", side_effect=frames):
                self.assertEqual(hook.display(self.state, "h", "t", rename), "running_only")
            for running in ("Terminal", "✅ Terminal 5", "⠧ Other | demo"):
                with patch.object(hook, "read", return_value=("i", label, running)):
                    self.assertEqual(hook.display(self.state, "h", "t", None), "ambiguous_title")

    def test_post_write_rename_does_not_confirm_old_body(self):
        original = ("i", "Probe", "Probe")
        def rename(*args):
            return {"rename": {"handle": "h", "tabId": "t", "title": args[-1]}}
        with patch.object(hook, "read", side_effect=[original, original, ("i", "Other", "🤖 Probe")]):
            self.assertEqual(hook.display(self.state, "h", "t", rename), "changed_after_write")
            self.assertNotIn("title_digest", self.state)

    def test_split_pane_rejected(self):
        layout = dict(terminals=[dict(handle="h", tabId="t", incarnationId="i", worktreeId="w",
                                      leafId="l", connected=True, title="x")],
                      visualLayouts=[dict(worktreeId="w", root=dict(tabId="t", title="x", panes={"children": []}))])
        with self.assertRaises(ValueError):
            hook.read(lambda *a: layout, "h", "t")

    def test_no_terminal_no_storage_and_hook_errors_do_not_block(self):
        self.assertEqual(hook.invoke("codex", "start", self.data), "inactive")
        self.assertFalse((self.home / ".local").exists())
        for client in hook.EVENTS:
            r = subprocess.run([sys.executable, hook.__file__, "hook", "--client", client],
                               input="invalid", text=True, capture_output=True)
            self.assertEqual(r.returncode, 0)
            self.assertIn(r.stdout.strip(), ("", "{}"))

    def test_macos_path_fallback(self):
        os.environ.update(ORCA_TAB_ID="tab", ORCA_TERMINAL_HANDLE="handle")
        for dev, name in (("", "orca"), ("dev", "orca-dev")):
            os.environ["ORCA_DEV_REPO_ROOT"] = dev
            with self.subTest(name=name), patch.object(sys, "platform", "darwin"), \
                    patch.object(hook.shutil, "which", return_value="/bin/" + name) as which, \
                    patch.object(subprocess, "run", side_effect=OSError) as run:
                self.assertEqual(hook.invoke("codex", "start", self.data), "unavailable")
                which.assert_called_once_with(name)
                self.assertEqual(run.call_args.args[0][:3], ["/bin/" + name, "terminal", "list"])

    def test_cli_precedence_and_guards(self):
        os.environ.update(ORCA_TAB_ID="tab", ORCA_TERMINAL_HANDLE="handle")
        with patch.object(hook.shutil, "which") as which, patch.object(sys, "platform", "darwin"):
            with patch.dict(os.environ, ORCA_CLI_COMMAND="/custom/orca"), \
                    patch.object(subprocess, "run", side_effect=OSError) as run:
                self.assertEqual(hook.invoke("codex", "start", self.data), "unavailable")
                self.assertEqual(run.call_args.args[0][0], "/custom/orca")
            for env in (dict(AGENTS_STATUS_DISABLE="1"), dict(ORCA_CLI_COMMAND="relative")):
                with patch.dict(os.environ, env):
                    self.assertEqual(hook.invoke("codex", "start", self.data), "inactive")
            with patch.object(sys, "platform", "linux"):
                self.assertEqual(hook.invoke("codex", "start", self.data), "inactive")
            which.assert_not_called()
            for result in (None, "relative/orca"):
                which.return_value = result
                self.assertEqual(hook.invoke("codex", "start", self.data), "inactive")

    def test_private_state_contains_no_payload(self):
        os.environ.update(ORCA_CLI_COMMAND="/missing", ORCA_TAB_ID="tab", ORCA_TERMINAL_HANDLE="handle")
        self.assertEqual(hook.invoke("codex", "start", dict(self.data, prompt="secret input")), "unavailable")
        self.assertEqual(hook.invoke("codex", "stop", dict(self.data, last_assistant_message="secret reply")), "unavailable")
        state, = self.home.rglob("*.json")
        for text in ("secret", "demo", "handle"):
            self.assertNotIn(text, state.read_text())
        self.assertEqual(state.stat().st_mode & 0o777, 0o600)

    def test_dry_run_install_repeat_remove_all_formats(self):
        for client, events in hook.EVENTS.items():
            with self.subTest(client=client):
                path = installer.target(client)
                path.parent.mkdir(parents=True, exist_ok=True)
                original = {"other": {"enabled": True}} if client == "agy" else {
                    "hooks": {events[0]: [{"hooks": [{"command": "keep-me"}]}]}, "extra": 1}
                path.write_text(json.dumps(original))
                preview = installer.install(client)
                self.assertEqual(json.loads(path.read_text()), original)
                installed = installer.install(client, approve=preview["plan_digest"])
                self.assertTrue(installed["applied"])
                self.assertEqual(installer.install(client)["action"], "unchanged")
                config = json.loads(path.read_text())
                group = config[installer.NAME if client == "agy" else "hooks"]
                for event in events:
                    row = group[event][-1]
                    command = row["command"] if "command" in row else row["hooks"][0]["command"]
                    self.assertIn("--client " + client, command)
                digest = installer.install(client, True)["plan_digest"]
                installer.install(client, True, digest)
                self.assertEqual(json.loads(path.read_text()), original)

    def test_remove_preserves_empty_event_lists(self):
        original = {"hooks": {"BeforeAgent": [], "AfterAgent": []}}
        path = installer.target("gemini")
        path.parent.mkdir()
        path.write_text(json.dumps(original))
        installer.install("gemini", approve=installer.install("gemini")["plan_digest"])
        self.assertEqual(installer.install("gemini")["action"], "unchanged")
        installer.install("gemini", True, installer.install("gemini", True)["plan_digest"])
        self.assertEqual(json.loads(path.read_text()), original)

    def test_drift_and_existing_noncanonical_hooks(self):
        plan = installer.install("codex")
        path = installer.target("codex")
        path.parent.mkdir()
        path.write_text('{"other": true}')
        with self.assertRaises(ValueError):
            installer.install("codex", approve=plan["plan_digest"])
        self.assertEqual(json.loads(path.read_text()), {"other": True})
        with self.assertRaises(ValueError):
            installer.merge({"hooks": {"post_tool_use": []}}, "codex", "cmd", False)
