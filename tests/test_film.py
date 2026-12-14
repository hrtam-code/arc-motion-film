import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

from arcfilm.__main__ import choose_mode, main
from arcfilm.film import DEFAULT_BGM, audio_args, load_board, sources, plate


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

    @patch("arcfilm.__main__.shutil.which", return_value="installed")
    @patch("arcfilm.__main__.render")
    def test_audio_options(self, render, _which):
        self.assertTrue(DEFAULT_BGM.is_file())
        custom = self.work / "custom.wav"
        for mode in ("local", "video"):
            for options, expected in [([], DEFAULT_BGM), (["--mute"], None),
                                      (["--audio", str(custom)], custom)]:
                with patch("sys.argv", ["arcfilm", "render", str(self.work),
                                        "--mode", mode, "--clean", *options]):
                    main()
                render.assert_called_with(self.work, mode, None, expected)

    def test_audio_timing(self):
        self.assertEqual(audio_args(None, 20), ["-an"])
        info = b'{"streams":[{"codec_name":"aac","duration":"20.010"}]}'
        with patch("arcfilm.film.sp.check_output", return_value=info):
            self.assertEqual(audio_args(DEFAULT_BGM, 20)[-2:], ["-c:a", "copy"])
            for seconds in (6, 24):
                args = audio_args(DEFAULT_BGM, seconds)
                filters = args[args.index("-af")+1]
                self.assertIn(f"atrim=duration={seconds}", filters)
                self.assertIn("afade=t=out", filters)
            self.assertIn("apad,atrim=duration=24", audio_args(self.work / "clip.mp4", 24))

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
