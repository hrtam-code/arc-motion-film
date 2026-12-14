"""Offline tests for video generation. All network and credential access is mocked."""
from contextlib import ExitStack, redirect_stdout
from io import BytesIO, StringIO
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from arcfilm import h3


class H3Test(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.work = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.jobs = [
            dict(name="opening", shots=[1, 2], seconds=4, prompt="风吹树叶"),
            dict(name="sea", shots=[3], seconds=4, prompt="海面起伏"),
        ]
        frames = self.work / "frames_raw"
        frames.mkdir()
        for n in range(1, 4):
            (frames / f"shot_{n:02}.png").write_bytes(bytes([n]))
        self.ready = self.work / "jobs" / "opening" / "original.mp4"
        self.submissions = []
        self.balance = "100"
        stack.enter_context(patch.dict(os.environ, METASO_API_KEY="offline-test"))
        stack.enter_context(patch.object(h3, "_request", side_effect=self.api))
        stack.enter_context(patch.object(h3, "urlopen", side_effect=self.media))
        stack.enter_context(redirect_stdout(StringIO()))

    def api(self, path, body=None, *, idempotency=None):
        if path == "credits/estimate":
            return {"errCode": 0, "data": {"totalCreditCost": "40.80"}}
        if path == "credits/balance":
            return {"balance": self.balance}
        if path == "video_generation":
            self.assertTrue(idempotency)
            self.submissions.append(body)
            return {"task_id": str(len(self.submissions))}
        self.assertTrue(path.startswith("query/video_generation/"))
        return {"task": {"status": "succeeded", "content": {"url": "https://example.invalid/clip"}}}

    def media(self, req, **kwargs):
        self.assertNotIn("Authorization", req.headers)
        stream = BytesIO(b"clip")
        stream.status = 200
        stream.headers = {"Content-Length": "4"}
        return stream

    def run_paid(self, cap="81.60"):
        h3.run_jobs(self.jobs, self.work, submit=True, budget=cap)

    def test_plan_only(self):
        with patch.dict(os.environ, METASO_API_KEY=""):
            h3.run_jobs(self.jobs, self.work)
            with self.assertRaises(RuntimeError):
                self.run_paid()
        h3._request.assert_not_called()
        h3.run_jobs(self.jobs, self.work, budget="100")
        self.assertEqual([c.args[0] for c in h3._request.call_args_list], ["credits/estimate"]*2)
        self.assertFalse((self.work / "jobs").exists())

    def test_cap_applies_to_whole_batch(self):
        for bad in (None, "", "NaN", "Infinity", "-1", "0", "81.59"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.run_paid(bad)
        self.balance = "81.59"
        with self.assertRaises(RuntimeError):
            self.run_paid()
        self.assertEqual(self.submissions, [])

    def test_validate_all_inputs_before_posting(self):
        for bad in (dict(name="../outside"), dict(name="OPENING"), dict(name="con"),
                    dict(shots=[]), dict(shots=[1]*10), dict(shots=[-1]),
                    dict(seconds=3), dict(seconds=16), dict(shots=[99]), dict(prompt=" ")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                h3.run_jobs([self.jobs[0], dict(self.jobs[1], **bad)], self.work,
                            submit=True, budget="100")
        self.assertEqual(self.submissions, [])

    def test_generate_and_reuse(self):
        self.run_paid()
        self.assertEqual(self.ready.read_bytes(), b"clip")
        self.assertEqual(len(self.submissions), 2)
        group, single = self.submissions
        self.assertEqual(group["resolution"], "768P")
        self.assertEqual([p["role"] for p in group["content"][1:]], ["reference_image"]*2)
        self.assertEqual(single["content"][1]["role"], "first_frame")
        state = (self.ready.parent / "task.json").read_text()
        self.assertNotIn("offline-test", state)
        self.assertNotIn("https://", state)
        h3._request.reset_mock()
        self.run_paid()
        h3._request.assert_not_called()
        self.jobs[0]["prompt"] = "修改后"
        with self.assertRaises(ValueError):
            self.run_paid()
        self.assertEqual(len(self.submissions), 2)

    def test_resume_with_saved_task_and_partial_download(self):
        h3.urlopen.side_effect = OSError("interrupted")
        with self.assertRaises(RuntimeError):
            self.run_paid()
        self.assertFalse(self.ready.exists())
        self.assertEqual(len(self.submissions), 2)
        self.ready.with_suffix(".part").write_bytes(b"cl")
        tail = BytesIO(b"ip")
        tail.status = 206
        tail.headers = {"Content-Range": "bytes 2-3/4", "Content-Length": "2"}
        h3.urlopen.side_effect = [tail, self.media(h3.Request("https://example.invalid/"))]
        self.run_paid()
        self.assertEqual(h3.urlopen.call_args_list[-2].args[0].headers["Range"], "bytes=2-")
        self.assertEqual(self.ready.read_bytes(), b"clip")
        self.assertEqual(len(self.submissions), 2)

    def test_ambiguous_post_must_not_repeat(self):
        def disconnected(path, *args, **kwargs):
            if path == "video_generation":
                raise TimeoutError
            return self.api(path, *args, **kwargs)

        h3._request.side_effect = disconnected
        with self.assertRaises(TimeoutError):
            self.run_paid()
        h3._request.reset_mock()
        with self.assertRaises(RuntimeError):
            self.run_paid()
        h3._request.assert_not_called()

    def test_prior_quote_counts_towards_cap(self):
        h3.run_jobs(self.jobs[:1], self.work, submit=True, budget="40.8")
        with self.assertRaises(ValueError):
            self.run_paid("81.59")
        self.assertEqual(len(self.submissions), 1)
