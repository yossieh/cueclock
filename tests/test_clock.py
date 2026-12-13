import contextlib
import io
from pathlib import Path
import tempfile
import unittest

from cueclock import Cue, audit, main, millis, parse, stamp, transform


class Timeline(unittest.TestCase):
    def setUp(self):
        self.cues = list(parse(Path("examples/scene.srt").read_text(encoding="utf8")))

    def test_roundtrip(self):
        for t in (0, 1, 60000, 3599999, 360000000):
            self.assertEqual(millis(stamp(t)), t)

    def test_negative_shift(self):
        self.assertEqual(list(transform(self.cues, -1000, None))[0].start, 0)
        with self.assertRaises(ValueError):
            list(transform(self.cues, -1001, None))

    def test_two_points(self):
        result = list(transform(self.cues, None, ["00:00:01,000=00:00:02,000",
                                                  "00:01:01,000=00:01:08,000"]))
        self.assertEqual([c.start for c in result], [2000, 11900, 68000])
        self.assertEqual(result[1].text, self.cues[1].text)
        self.assertEqual(result[-1].end, 70200)

    def test_bad_anchors(self):
        for count in (1, 2, 3):
            with self.assertRaises(ValueError):
                list(transform(self.cues, None, ["00:00:00,000=00:00:00,000"] * count))

    def test_invalid(self):
        for text in ("", "1\n00:60:00,000 --> 00:61:10,000\nx", "one", "1\nfoo\nbar"):
            with self.assertRaises(ValueError):
                list(parse(text))

    def test_nested(self):
        cues = [Cue(1, 0, 90, "a"), Cue(2, 3, 8, "b"), Cue(3, 12, 20, "c")]
        self.assertEqual([x["with"] for x in audit(cues)], [1, 1])

    def test_touching(self):
        self.assertFalse(list(audit([Cue(1, 0, 10, "a"), Cue(2, 10, 11, "b")])))

    def test_invalid_order(self):
        cues = [Cue(1, 5, 7, "a"), Cue(3, 2, 2, "b")]
        self.assertEqual({i["issue"] for i in audit(cues)},
                         {"duration", "numbering", "out_of_order"})

    def test_output(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            source = Path(tmp) / "in.srt"
            source.write_bytes(b"\xef\xbb\xbf" + self.cues[0].render().replace("\n", "\r\n").encode())
            dest = Path(tmp) / "new.srt"
            args = [str(source), "--shift", "10", "-o", str(dest)]
            self.assertEqual(main(args), 0)
            self.assertEqual(main(args), 2)
            self.assertIn("00:00:01,010", dest.read_text())
            dest.unlink()
            source.write_text("2\n00:00:01,000 --> 00:00:02,000\nhello")
            self.assertEqual(main(args), 1)
            self.assertFalse(dest.exists())

    def test_out_of_order_overlap(self):
        cues = [Cue(1, 10, 12, "a"), Cue(2, 1, 4, "b"), Cue(3, 2, 3, "c")]
        self.assertIn({"block": 3, "issue": "overlap", "with": 2}, list(audit(cues)))
