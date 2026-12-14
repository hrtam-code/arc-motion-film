import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from arcfilm.__main__ import choose_mode
from arcfilm.film import load_board, sources, plate


class FilmTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name).resolve()
        self.board = {"fps": 24, "shots": [
            {"index": 1, "start": 0, "end": .5},
            {"index": 2, "start": .5, "end": 1},
        ]}
        self.raw = self.work / "frames_raw"
        self.raw.mkdir()

    def save(self):
        (self.work / "storyboard.json").write_text(json.dumps(self.board), encoding="utf8")
        return load_board(self.work)

    def test_menu(self):
        with patch("sys.stdin.isatty", return_value=True), patch("builtins.input", side_effect=["", "2"]):
            self.assertEqual(choose_mode(None), "local")
            self.assertEqual(choose_mode(None), "video")
        with patch("sys.stdin.isatty", return_value=False):
            self.assertEqual(choose_mode(None), "local")

    def test_invalid_edit(self):
        self.board["shots"][1]["start"] = .625
        with self.assertRaises(ValueError):
            self.save()

    def test_modes_and_priority(self):
        self.board["jobs"] = [dict(name="start", shots=[1], seconds=4, prompt="Rain")]
        _, shots, jobs = self.save()
        for i in (1, 2):
            (self.raw / f"shot_{i:02}.png").touch()
        with self.assertRaises(ValueError):
            sources(self.work, "video", shots, jobs)
        original = self.work / "jobs" / "start" / "original.mp4"
        original.parent.mkdir(parents=True)
        original.touch()
        self.assertEqual(sources(self.work,"video",shots,jobs)[1][0],original)
        clip = self.work / "clips_override" / "shot_01.mp4"
        clip.parent.mkdir()
        clip.touch()
        self.assertEqual(sources(self.work, "local", shots, jobs), {})
        self.assertEqual(sources(self.work, "video", shots, jobs), {1: (clip, None, 0, 1)})

    def test_alignment(self):
        arr = np.zeros((768, 1366, 3), dtype="uint8")
        arr[426:] = 255
        Image.fromarray(arr).save(self.raw / "shot_01.png")
        im = plate(self.work, {"index": 1})
        self.assertEqual(np.argmax(np.array(im)[:, 683, 0]), 388)

    def test_example(self):
        path = Path(__file__).resolve().parents[1] / "examples" / "maoming.json"
        (self.work / "storyboard.json").write_bytes(path.read_bytes())
        fps, shots, jobs = load_board(self.work)
        self.assertEqual((fps, len(shots), sum(s["frames"] for s in shots)), (24, 38, 480))
        self.assertEqual([j["shots"] for j in jobs], [[1,2,3], [38]])
