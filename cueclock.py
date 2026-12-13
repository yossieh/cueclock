"""Audit SRT timelines and repair constant offsets or linear drift."""
import argparse
from dataclasses import dataclass
from fractions import Fraction
import json
from pathlib import Path
import re
import sys

STAMP = r"[0-9]{2,}:[0-5][0-9]:[0-5][0-9],[0-9]{3}"


def millis(value):
    if not re.fullmatch(STAMP, value):
        raise ValueError("expected HH:MM:SS,mmm")
    h, m, s, ms = map(int, re.split("[:,]", value))
    return ((h * 60 + m) * 60 + s) * 1000 + ms


def stamp(ms):
    seconds, ms = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02},{ms:03}"


@dataclass(frozen=True)
class Cue:
    number: int
    start: int
    end: int
    text: str

    def render(self):
        return f"{self.number}\n{stamp(self.start)} --> {stamp(self.end)}\n{self.text}\n"


def parse(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
    for pos, block in enumerate(re.split(r"\n(?:[ \t]*\n)+", text), 1):
        parts = block.split("\n", 2)
        if len(parts) != 3 or not parts[2].strip() or not re.fullmatch("[0-9]+", parts[0]):
            raise ValueError(f"invalid SRT block {pos}")
        match = re.fullmatch(f"({STAMP})[ \\t]+-->[ \\t]+({STAMP})", parts[1])
        if not match:
            raise ValueError(f"invalid timing at block {pos}")
        yield Cue(int(parts[0]), millis(match[1]), millis(match[2]), parts[2])


def audit(cues):
    for pos, cue in enumerate(cues, 1):
        if cue.number != pos:
            yield {"block": pos, "issue": "numbering"}
        if cue.start >= cue.end:
            yield {"block": pos, "issue": "duration"}
        if pos > 1 and cue.start < cues[pos-2].start:
            yield {"block": pos, "issue": "out_of_order"}
    # Sort for overlap detection even when the input order itself is wrong.
    furthest_end = -1
    for pos, cue in sorted(enumerate(cues, 1), key=lambda item: item[1].start):
        if cue.end <= cue.start:
            continue
        if cue.start < furthest_end:
            yield {"block": pos, "issue": "overlap", "with": furthest_pos}
        if cue.end > furthest_end:
            furthest_end, furthest_pos = cue.end, pos


def transform(cues, offset, anchors):
    if anchors:
        pairs = [tuple(map(millis, a.split("="))) for a in anchors]
        if len(pairs) != 2 or any(len(p) != 2 for p in pairs):
            raise ValueError("supply two ORIGINAL=TARGET anchors")
        (a, b), (c, d) = pairs
        if c <= a or d <= b:
            raise ValueError("anchor times must increase on both timelines")
        rate = Fraction(d - b, c - a)
        offset = b - a * rate
    else:
        rate = 1
    for pos, cue in enumerate(cues, 1):
        start = round(cue.start * rate + offset)
        end = round(cue.end * rate + offset)
        if start < 0 or end <= start:
            raise ValueError(f"negative start or nonpositive duration at block {pos}")
        yield Cue(cue.number, start, end, cue.text)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--shift", type=int, metavar="MS", help="signed milliseconds")
    mode.add_argument("--anchor", action="append", help="ORIGINAL=TARGET, supply twice")
    parser.add_argument("-o", "--output", type=Path, help="new SRT file for corrected cues")
    args = parser.parse_args(argv)
    if bool(args.output) != (args.shift is not None or args.anchor is not None):
        parser.error("retiming requires an output path and a shift or two anchors")
    try:
        cues = list(parse(args.input.read_text(encoding="utf-8-sig")))
        if args.output:
            cues = list(transform(cues, args.shift, args.anchor))
        issues = list(audit(cues))
        if args.output and not issues:
            with args.output.open("x", encoding="utf-8", newline="\n") as stream:
                stream.write("\n".join(cue.render() for cue in cues))
        print(json.dumps({"cues": len(cues), "issues": issues}))
        return int(bool(issues))
    except (ValueError, OSError) as exc:
        print(f"cueclock: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
