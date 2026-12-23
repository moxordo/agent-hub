import tempfile
import unittest
from pathlib import Path

from broker import Broker


class BrokerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.broker = Broker(str(Path(self.tmp.name) / "test.sqlite3"))

    def tearDown(self):
        self.tmp.cleanup()

    def test_task_lifecycle_and_replay(self):
        task, created = self.broker.create_task({
            "title": "Check Claude Code",
            "body": "Validate MCP Events",
            "requester": "muse",
            "assignee": "claude-code",
            "idempotency_key": "test-1",
        })
        self.assertTrue(created)
        again, created_again = self.broker.create_task({
            "title": "duplicate", "requester": "muse", "idempotency_key": "test-1",
        })
        self.assertFalse(created_again)
        self.assertEqual(task["task_id"], again["task_id"])

        self.broker.transition(task["task_id"], "claim", {"actor": "claude-code"})
        self.broker.transition(task["task_id"], "progress", {"actor": "claude-code", "message": "working"})
        done = self.broker.transition(task["task_id"], "complete", {
            "actor": "claude-code", "result": {"ok": True},
        })
        self.assertEqual(done["status"], "completed")
        self.assertEqual(done["result"], {"ok": True})

        events = self.broker.poll_events(after=0)
        self.assertEqual([e["type"] for e in events["events"]], [
            "agent.task.requested", "agent.task.claimed",
            "agent.task.progress", "agent.task.completed",
        ])
        replay = self.broker.poll_events(after=events["events"][1]["seq"])
        self.assertEqual(len(replay["events"]), 2)


if __name__ == "__main__":
    unittest.main()
