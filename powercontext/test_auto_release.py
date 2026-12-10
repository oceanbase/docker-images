"""Regression coverage for the automatic image publication admission contract."""
import contextlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("auto_release", Path(__file__).with_name("auto-release.py"))
receiver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(receiver)
SHA = "e1dc57bde66153fafbeebc4c35c0cb0e83f840df"


class ReleaseAdmissionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.event = Path(self.tmp.name) / "event.json"
        self.output = Path(self.tmp.name) / "output"
        env = patch.dict(os.environ, {
            "GITHUB_EVENT_PATH": str(self.event), "GITHUB_OUTPUT": str(self.output),
            "GITHUB_EVENT_NAME": "repository_dispatch",
            "RELEASE_VERSION": "1.6.2", "RELEASE_REVISION": SHA,
            "GITHUB_SHA": "c" * 40, "GITHUB_RUN_ID": "123",
        })
        env.start()
        self.addCleanup(env.stop)
        self.state = {}
        self.writes = []
        api = patch.object(receiver, "api", side_effect=self.api)
        api.start()
        self.addCleanup(api.stop)

    def api(self, path, data=None, missing_ok=False):
        if data is not None:
            self.writes.append((path, data))
            return {"sha": "d" * 40}
        if "/releases/tags/" in path:
            return {"tag_name": "powercontext-v1.6.2", "published_at": "2026-12-07",
                    "draft": self.state.get("draft", False),
                    "prerelease": self.state.get("prerelease", False)}
        if "/commits/" in path:
            return {"sha": self.state.get("commit", SHA)}
        if "/git/ref/" in path:
            if not self.state.get("receipt"):
                return None
            return {"object": {"type": "tag", "sha": "a" * 40}}
        if "/git/tags/" in path:
            return {"message": json.dumps({"version": "1.6.2",
                    "source_revision": self.state.get("receipt_revision", SHA)})}
        raise AssertionError(path)

    def resolve(self, overrides=None, manual=False):
        values = {"release_tag": "powercontext-v1.6.2", "source_revision": SHA}
        values.update(overrides or {})
        os.environ["GITHUB_EVENT_NAME"] = "workflow_dispatch" if manual else "repository_dispatch"
        self.event.write_text(json.dumps({"inputs" if manual else "client_payload": values}))
        self.output.write_text("")
        with contextlib.redirect_stdout(io.StringIO()):
            receiver.resolve()
        return dict(line.split("=", 1) for line in self.output.read_text().splitlines())

    def test_notifications_default_to_dry_run_and_never_write(self):
        self.assertEqual(self.resolve()["dry_run"], "true")
        self.assertEqual(self.resolve({"dry_run": False})["dry_run"], "false")
        self.assertEqual(self.writes, [])

    def test_manual_dispatch_boolean_inputs(self):
        for value, expected in (("true", "true"), ("false", "false"), (True, "true"), (False, "false")):
            with self.subTest(value=value):
                self.assertEqual(self.resolve({"dry_run": value}, manual=True)["dry_run"], expected)

    def test_rejects_unpublished_or_moved_release(self):
        for state in ({"draft": True}, {"prerelease": True}, {"commit": "b" * 40}):
            with self.subTest(state=state):
                self.state = state
                with self.assertRaises(ValueError):
                    self.resolve()

    def test_rejects_invalid_notification_inputs(self):
        for values in ({"release_tag": "powercontext-v1.6.2;echo bad"},
                       {"release_tag": "powercontext-v1.6.2rc1"},
                       {"source_revision": "short"}, {"dry_run": "false"}):
            with self.subTest(values=values):
                with self.assertRaises(ValueError):
                    self.resolve(values)

    def test_duplicate_release_is_reported_and_source_reuse_rejected(self):
        self.state = {"receipt": True}
        self.assertEqual(self.resolve({"dry_run": False})["published"], "true")
        self.state["receipt_revision"] = "b" * 40
        with self.assertRaises(ValueError):
            self.resolve()

    def test_receipt_records_source_and_workflow_identity(self):
        receiver.record_receipt()
        record = json.loads(self.writes[0][1]["message"])
        self.assertEqual(record["source_revision"], SHA)
        self.assertEqual(record["workflow_revision"], "c" * 40)
        self.assertEqual(self.writes[1][1]["ref"], "refs/tags/powercontext-image-published-1.6.2")
        self.assertEqual(self.writes[1][1]["sha"], "d" * 40)

    def test_existing_receipt_is_not_written_again(self):
        self.state = {"receipt": True}
        receiver.record_receipt()
        self.assertEqual(self.writes, [])


if __name__ == "__main__":
    unittest.main()
