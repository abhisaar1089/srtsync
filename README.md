# srtsync

Check whether an `.srt` subtitle file matches a video, and fix its timing if it can.

It detects where speech happens in the video's audio and lines that up against the
subtitle cues, trying many delays and common frame-rate conversions
(23.976 ↔ 25, 24 ↔ 25, 29.97 ↔ 25, ...). It then re-checks the fit section by
section to catch subtitles made for a different cut of the movie.

## Requirements

- Python 3.9+
- [NumPy](https://numpy.org/) (`pip install numpy`)
- [ffmpeg](https://ffmpeg.org/) and `ffprobe` on your `PATH` (`brew install ffmpeg` on macOS)

## Usage

```sh
python3 srtsync.py movie.mkv subs.srt
```

| Verdict | Meaning | Result |
|---|---|---|
| **IN SYNC** | Subtitles already match | Nothing written |
| **FIXABLE** | Constant delay and/or frame-rate mismatch | Writes `subs.synced.srt` |
| **PARTIAL** | Delay changes during the movie (different cut/edition) | Lists the off sections; `--piecewise` fixes each part |
| **WON'T WORK** | Timing doesn't follow this video's dialogue (likely a different movie) | Nothing written |

Exit codes: `0` in sync / fixed, `1` partial (not fixed), `2` won't work.

### Options

| Option | Description |
|---|---|
| `-o OUT.srt` | Where to write the fixed file (default `<subs>.synced.srt`; the original is never overwritten) |
| `--check-only` | Only report the verdict, don't write a file |
| `--audio-track N` | Audio track to analyse, `0` = first (default: English track if tagged, else first) |
| `--piecewise` | For PARTIAL results, fix each section of the movie separately |
| `--max-offset S` | Largest delay to search, in seconds (default 600) |

### Example

```
Best fit:  delay -4.61 s, frame-rate change: none
           match confidence 17.2 (below 6 = unreliable)
           speech under subtitles: 46% as-is -> 56% fixed  (random would be ~44%)

Verdict:   FIXABLE - one constant correction fixes the whole file
           Wrote: subs.synced.srt
```

## Limitations

- Works on external `.srt` files only, not subtitles embedded in the video.
- Needs a reasonable amount of dialogue; very quiet or music-heavy films give lower confidence.
- Fixed output is always written as UTF-8.
