import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SRC = Path(__file__).resolve().parent.parent / "src" / "bin" / "claude-sessions.py"
spec = importlib.util.spec_from_file_location("claude_sessions", SRC)
cs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cs)


def write_session(folder, sid, records):
    path = Path(folder) / f"{sid}.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in records) + "\n")
    return path


class SessionInfoTest(unittest.TestCase):
    def test_title_prompt_and_latest_recap(self):
        with tempfile.TemporaryDirectory() as d:
            path = write_session(d, "abc", [
                {"type": "user", "cwd": d, "message": {"content": "build the thing"}},
                {"type": "ai-title", "aiTitle": "Thing builder"},
                {"type": "system", "subtype": "away_summary", "content": "Old recap."},
                {"type": "system", "subtype": "away_summary",
                 "content": "New recap. Next, commit. (turn off recaps in /config)"},
            ])
            info = cs.session_info(path)
        self.assertEqual(info["title"], "Thing builder")
        self.assertEqual(info["prompt"], "build the thing")
        self.assertEqual(info["recap"], "New recap. Next, commit.")

    def test_custom_title_wins_and_no_recap(self):
        with tempfile.TemporaryDirectory() as d:
            path = write_session(d, "abc", [
                {"type": "ai-title", "aiTitle": "Auto"},
                {"type": "custom-title", "customTitle": "Mine"},
            ])
            info = cs.session_info(path)
        self.assertEqual(info["title"], "Mine")
        self.assertIsNone(info["recap"])


class LatestTest(unittest.TestCase):
    def test_skips_ids_and_titles_but_keeps_count(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "proj"
            folder.mkdir()
            for i, title in enumerate(["A", "B", "C", "D"]):
                path = write_session(folder, f"s{i}", [{"type": "custom-title", "customTitle": title}])
                os.utime(path, (1000 + i, 1000 + i))
            with mock.patch.object(cs, "PROJECTS", Path(d)), mock.patch.object(cs, "INFO_CACHE", Path(d) / "c.json"):
                got = cs.latest(2, {"s3"}, {"C"})
        self.assertEqual([s["title"] for s in got], ["B", "A"])


class PlanTidyTest(unittest.TestCase):
    def test_prompt_close_leave_and_skip_busy(self):
        def ws(ref, title, *procs):
            return {"ref": ref, "title": title, "procs": set(procs) or {"login", "zsh"}}
        spaces = [
            ws("w1", "Twin"), ws("w2", "Twin"), ws("w3", "Twin"),
            ws("w4", "Running"), ws("w5", "Stranger"),
            ws("w6", "Twin", "login", "zsh", "claude"),
            dict(ws("w7", "Twin"), tag="t9"),
        ]
        sessions = [
            {"id": "t1", "title": "Twin"}, {"id": "t2", "title": "Twin"},
            {"id": "r1", "title": "Running"},
        ]
        plan = [(a, w["ref"], s and s["id"]) for a, w, s in cs.plan_tidy(spaces, sessions, {"r1"})]
        self.assertEqual(plan, [
            ("prompt", "w1", "t1"), ("prompt", "w2", "t2"), ("leave", "w3", None),
            ("close", "w4", None), ("leave", "w5", None),
        ])


class PromptMatchTest(unittest.TestCase):
    def test_only_exact_prompt_command_lines(self):
        py = "/Library/Python.app/Contents/MacOS/Python"
        self.assertEqual(cs.prompt_session(f"{py} /x/{SRC.name} ask abc-123"), "abc-123")
        self.assertIsNone(cs.prompt_session(f"{py} -c import subprocess; 'ask' in args; f'{{me}} ask {{sid}}'"))
        self.assertIsNone(cs.prompt_session(f"{py} /x/{SRC.name} ask abc-123 extra"))
        self.assertIsNone(cs.prompt_session(f"{py} /x/{SRC.name} load -n 3"))

    def test_never_a_workspace_running_claude(self):
        w = {"procs": {"login", "zsh", "claude", "Python"}, "pids": {"1"}}
        with mock.patch.object(cs, "_ps", lambda *a: f"python3 /x/{SRC.name} ask abc"):
            self.assertIsNone(cs.waiting_prompt(w))
            self.assertEqual(cs.waiting_prompt({"procs": {"Python"}, "pids": {"1"}}), "abc")


class HiddenListTest(unittest.TestCase):
    def test_removed_sessions_hide_and_reopened_ones_unhide(self):
        st = {"listed": {"a", "b", "c"}, "hidden": {"old", "back"}}
        st = cs.reconcile(st, present={"a"}, busy={"back", "c"})
        self.assertEqual(st["hidden"], {"old", "b"})   # b's workspace went away; c is running elsewhere
        self.assertEqual(st["listed"], {"a"})

    def test_present_by_tag_then_title(self):
        spaces = [{"ref": "w1", "title": "x", "tag": "t1"}, {"ref": "w2", "title": "Twin", "tag": None}]
        sessions = [{"id": "t1", "title": "x"}, {"id": "p", "title": "Twin"}, {"id": "q", "title": "Twin"},
                    {"id": "r", "title": "Other"}]
        self.assertEqual(cs.present_sessions(spaces, sessions), {"t1", "p", "q"})

    def test_state_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            with mock.patch.object(cs, "STATE", Path(d) / "sub" / "state.json"):
                self.assertEqual(cs.load_state(), {"listed": set(), "hidden": set()})
                cs.save_state({"listed": {"b", "a"}, "hidden": {"z"}})
                self.assertEqual(cs.load_state(), {"listed": {"a", "b"}, "hidden": {"z"}})


class ClaudeCommandTest(unittest.TestCase):
    def test_prefers_cmux_wrapper(self):
        with tempfile.TemporaryDirectory() as d:
            shim = Path(d) / "claude"
            shim.write_text("#!/bin/sh\n")
            shim.chmod(0o700)
            with mock.patch.dict(os.environ, {"CMUX_CLAUDE_WRAPPER_SHIM": str(shim)}):
                self.assertEqual(cs.claude_command(), str(shim))
            with mock.patch.dict(os.environ, {"CMUX_CLAUDE_WRAPPER_SHIM": str(Path(d) / "missing")}):
                self.assertEqual(cs.claude_command(), "claude")


class TitleFallbackTest(unittest.TestCase):
    def test_only_a_unique_closed_title_matches(self):
        sessions = [{"id": "a", "title": "Solo"}, {"id": "b", "title": "Twin"}, {"id": "c", "title": "Twin"}]
        self.assertEqual(cs.title_session("Solo", sessions, set()), "a")
        self.assertIsNone(cs.title_session("Solo", sessions, {"a"}))
        self.assertIsNone(cs.title_session("Twin", sessions, set()))
        self.assertIsNone(cs.title_session("Nobody", sessions, set()))


class InfoCacheTest(unittest.TestCase):
    def test_reuses_unchanged_files_and_rereads_changed_ones(self):
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "proj"
            folder.mkdir()
            path = write_session(folder, "s1", [{"type": "custom-title", "customTitle": "One"}])
            patches = (mock.patch.object(cs, "PROJECTS", Path(d)), mock.patch.object(cs, "INFO_CACHE", Path(d) / "c.json"))
            with patches[0], patches[1]:
                self.assertEqual([i["title"] for i in cs.cached_infos()], ["One"])
                with mock.patch.object(cs, "session_info", side_effect=AssertionError("re-read")):
                    self.assertEqual([i["title"] for i in cs.cached_infos()], ["One"])
                path.write_text(json.dumps({"type": "custom-title", "customTitle": "Renamed"}) + "\n")
                self.assertEqual([i["title"] for i in cs.cached_infos()], ["Renamed"])


class RecordedSessionTest(unittest.TestCase):
    def run_with(self, payload):
        done = mock.Mock(stdout=json.dumps(payload))
        with mock.patch.object(cs.subprocess, "run", return_value=done):
            return cs.recorded_session("W1")

    def test_newest_record_for_this_workspace(self):
        sessions = [
            {"session_id": "old", "workspace_id": "W1", "updated_at": "2026-12-22T10:00:00Z"},
            {"session_id": "new", "workspace_id": "W1", "updated_at": "2026-12-22T18:00:00Z"},
            {"session_id": "elsewhere", "workspace_id": "W2", "updated_at": "2026-12-23T09:00:00Z"},
        ]
        self.assertEqual(self.run_with({"sessions": sessions}), "new")

    def test_nothing_recorded_or_bad_output(self):
        self.assertIsNone(self.run_with({"sessions": []}))
        done = mock.Mock(stdout="not json")
        with mock.patch.object(cs.subprocess, "run", return_value=done):
            self.assertIsNone(cs.recorded_session("W1"))


class ClaudeProcessTest(unittest.TestCase):
    def test_names(self):
        self.assertTrue(cs._is_claude("claude"))
        self.assertTrue(cs._is_claude("/Users/x/.local/bin/claude"))
        self.assertTrue(cs._is_claude("/Users/x/.local/share/claude/versions/2.1.355"))
        self.assertTrue(cs._is_claude("claude bg-spare"))
        self.assertFalse(cs._is_claude("python3"))
        self.assertFalse(cs._is_claude("/usr/bin/claude-sessions.py"))
        self.assertFalse(cs._is_claude(""))


class BusyIdsTest(unittest.TestCase):
    def test_live_records_and_waiting_prompts(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "100.json").write_text(json.dumps({"pid": 100, "sessionId": "live"}))
            (Path(d) / "200.json").write_text(json.dumps({"pid": 200, "sessionId": "dead"}))
            (Path(d) / "300.json").write_text("not json")

            def fake_ps(*args):
                if args[:2] == ("-o", "comm="):
                    return "claude\n" if args[-1] == "100" else ""
                return f"/usr/bin/python3 /x/{SRC.name} ask waiting\n/bin/zsh -l\n"

            with mock.patch.object(cs, "LIVE_RECORDS", Path(d)), mock.patch.object(cs, "_ps", fake_ps):
                self.assertEqual(cs.busy_ids(), {"live", "waiting"})


if __name__ == "__main__":
    unittest.main()
