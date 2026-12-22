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
            with mock.patch.object(cs, "PROJECTS", Path(d)):
                got = cs.latest(2, {"s3"}, {"C"})
        self.assertEqual([s["title"] for s in got], ["B", "A"])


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
