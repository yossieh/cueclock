# cueclock

Fix subtitles that drift out of sync. Match two moments in an SRT file
to the same moments in the video. Cueclock recalculates every start and
end time, checks the resulting timeline and writes a new file.

Requires Python 3.10+. Run `python -m pip install .` in a virtual environment
or substitute `python cueclock.py` for `cueclock` below. No video upload,
media player or external runtime packages required.

## Two points fix a drifting track

In [the sample](examples/scene.srt), the first line starts at 1 second but
the speaker starts at 2. The last line starts at 61 seconds and should start
at 68. A constant delay would still leave one end out of sync.

```sh
cueclock examples/scene.srt \
  --anchor 00:00:01,000=00:00:02,000 \
  --anchor 00:01:01,000=00:01:08,000 \
  -o corrected.srt
```

The middle cue moves from 10.000 to 11.900 seconds. Use original time on the
left and target time on the right. Both pairs must increase. The same linear
correction extends beyond the anchors. Each endpoint is rounded once to the
nearest millisecond, with ties to even. Edits that cut out whole scenes need
separate corrections per segment.

## Check timing or apply a fixed delay

```sh
cueclock examples/scene.srt
cueclock examples/scene.srt --shift -250 -o earlier.srt
```

The first command prints `{"cues": 3, "issues": []}`. Positions in reports
are one-based file blocks. For each overlapping cue the report points to
one conflict, including overlaps inside a longer cue.

- **0** — clean timeline. If requested, the new file was written.
- **1** — numbering, duration, ordering or overlap issue. No file written.
- **2** — invalid input, impossible shift, existing destination or I/O error.
  Discard partial output after a write failure.

Cueclock expects UTF-8 SRT with numeric indices starting at 1, comma
milliseconds and blank lines between blocks. It accepts an optional BOM,
multiline captions and inline markup. Output uses LF and UTF-8 without BOM.
Positioning suffixes, WebVTT and intentional overlapping dialogue are outside
this strict format. The full subtitle file is held in memory.

## Contributing

Run `python -m unittest discover -s tests -v` from the checkout. Please use
short, original captions in test cases and include the expected timestamps.
MIT licensed.
