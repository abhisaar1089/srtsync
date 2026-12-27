#!/usr/bin/env python3
"""srtsync - check whether an .srt subtitle file matches a video, and fix its timing.

How it works:
  1. Speech activity is detected in the video's audio (ffmpeg, voice-band energy).
  2. The subtitle cues are turned into an on/off "someone is talking" signal.
  3. The two signals are cross-correlated over many offsets and frame-rate ratios
     (23.976 <-> 25 etc.) to find the timing that lines them up best.
  4. The fit is checked window by window across the whole movie to catch
     subtitles made for a different cut (extended edition, TV version...).

Verdicts:
  IN SYNC       subtitles already match, nothing to do
  FIXABLE       a constant delay and/or frame-rate change fixes it -> writes fixed file
  PARTIAL       different cut: the delay changes during the movie (use --piecewise)
  WON'T WORK    subtitles don't match this video's dialogue at all

Usage:
  srtsync.py VIDEO SUBS.srt [-o OUT.srt] [--audio-track N] [--piecewise] [--check-only]
"""

import argparse
import json
import os
import re
import subprocess
import sys

import numpy as np

HOP = 0.01            # analysis resolution: 10 ms
SR = 8000             # audio sample rate used for analysis
FPS_RATIOS = {
    "none": 1.0,
    "23.976->25": 25 / (24000 / 1001),
    "25->23.976": (24000 / 1001) / 25,
    "24->25": 25 / 24,
    "25->24": 24 / 25,
    "23.976->24": 24 / (24000 / 1001),
    "24->23.976": (24000 / 1001) / 24,
    "29.97->25": 25 / (30000 / 1001),
    "25->29.97": (30000 / 1001) / 25,
}


# ---------------------------------------------------------------- SRT I/O

TIME_RE = re.compile(
    r"(\d+):(\d{1,2}):(\d{1,2})[,.](\d{1,3})\s*-->\s*(\d+):(\d{1,2}):(\d{1,2})[,.](\d{1,3})")


def read_text(path):
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            text = raw.decode(enc)
            if enc == "utf-16" and "-->" not in text:
                continue
            return text, enc
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace"), "latin-1"


def to_sec(h, m, s, ms):
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000


def parse_srt(path):
    text, enc = read_text(path)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    cues = []
    for block in re.split(r"\n\s*\n", text):
        lines = block.strip("\n").split("\n")
        for i, line in enumerate(lines):
            m = TIME_RE.search(line)
            if m:
                start = to_sec(*m.groups()[:4])
                end = to_sec(*m.groups()[4:])
                body = "\n".join(lines[i + 1:]).strip()
                if end > start and body:
                    cues.append([start, end, body])
                break
    cues.sort(key=lambda c: c[0])
    return cues, enc


def fmt_time(t):
    t = max(0.0, t)
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def write_srt(path, cues):
    with open(path, "w", encoding="utf-8") as f:
        n = 0
        for start, end, body in cues:
            if end <= 0:
                continue
            n += 1
            f.write(f"{n}\n{fmt_time(start)} --> {fmt_time(end)}\n{body}\n\n")


# ---------------------------------------------------------------- video side

def probe(video):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "format=duration:stream=index,codec_type,r_frame_rate:stream_tags=language,title",
         "-of", "json", video], capture_output=True, text=True)
    if out.returncode != 0:
        sys.exit(f"ffprobe failed: {out.stderr.strip()}")
    info = json.loads(out.stdout)
    duration = float(info.get("format", {}).get("duration", 0) or 0)
    audio = [s for s in info.get("streams", []) if s.get("codec_type") == "audio"]
    video_st = [s for s in info.get("streams", []) if s.get("codec_type") == "video"]
    fps = None
    if video_st:
        try:
            num, den = video_st[0]["r_frame_rate"].split("/")
            fps = float(num) / float(den)
        except (KeyError, ValueError, ZeroDivisionError):
            pass
    return duration, audio, fps


def pick_audio_track(audio, wanted):
    if wanted is not None:
        if wanted >= len(audio):
            sys.exit(f"audio track {wanted} doesn't exist (video has {len(audio)})")
        return wanted
    for i, s in enumerate(audio):          # prefer English when there are several
        if s.get("tags", {}).get("language", "").lower() in ("eng", "en"):
            return i
    return 0


def speech_signal(video, track, duration):
    """Per-10ms voice-band log energy, read from ffmpeg in chunks."""
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-i", video, "-map", f"0:a:{track}",
           "-af", "highpass=f=300,lowpass=f=3400",
           "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    hop = int(SR * HOP)
    chunk_bytes = hop * 2 * 6000           # 60 s of audio per read
    energies, leftover, read_s = [], b"", 0.0
    while True:
        data = proc.stdout.read(chunk_bytes)
        if not data:
            break
        data = leftover + data
        usable = len(data) // (hop * 2) * hop * 2
        leftover = data[usable:]
        x = np.frombuffer(data[:usable], dtype=np.int16).astype(np.float32)
        frames = x.reshape(-1, hop)
        energies.append(np.log10((frames ** 2).mean(axis=1) + 1.0))
        read_s += len(frames) * HOP
        if duration:
            pct = min(100, read_s / duration * 100)
            print(f"\r  reading audio... {pct:5.1f}%", end="", file=sys.stderr, flush=True)
    proc.wait()
    print(file=sys.stderr)
    if proc.returncode != 0 or not energies:
        sys.exit(f"ffmpeg couldn't read the audio: {proc.stderr.read().decode().strip()}")
    return np.concatenate(energies)


def speech_mask(energy, coverage):
    """Binarise energy: loudest voice-band frames, relative to a slowly moving
    local baseline so that loud music scenes don't swamp everything."""
    win = int(30 / HOP)                     # 30 s rolling baseline
    k = np.ones(win) / win
    pad = np.pad(energy, (win // 2, win - win // 2 - 1), mode="edge")
    base = np.convolve(pad, k, mode="valid")
    rel = energy - base
    smooth = np.convolve(rel, np.ones(15) / 15, mode="same")   # 150 ms smoothing
    thr = np.quantile(smooth, 1 - np.clip(coverage, 0.1, 0.6))
    return smooth > thr


# ---------------------------------------------------------------- matching

def cue_mask(cues, n, scale=1.0, offset=0.0):
    m = np.zeros(n, dtype=bool)
    for start, end, _ in cues:
        a = int((start * scale + offset) / HOP)
        b = int((end * scale + offset) / HOP)
        a, b = max(a, 0), min(b, n)
        if b > a:
            m[a:b] = True
    return m


def xcorr(a, b, max_lag):
    """corr[lag] = sum a[t] * b[t - lag], for |lag| <= max_lag (in samples)."""
    n = len(a) + len(b)
    size = 1 << (n - 1).bit_length()
    r = np.fft.irfft(np.fft.rfft(a, size) * np.conj(np.fft.rfft(b, size)), size)
    lags = np.concatenate([np.arange(0, max_lag + 1), np.arange(-max_lag, 0)])
    vals = np.concatenate([r[:max_lag + 1], r[size - max_lag:]])
    return lags, vals


def best_offset(video_pm, cues, scale, max_lag_s):
    n = len(video_pm)
    sub_pm = np.where(cue_mask(cues, n, scale), 1.0, -1.0)
    lags, vals = xcorr(video_pm, sub_pm, int(max_lag_s / HOP))
    vals = vals / n
    i = int(np.argmax(vals))
    # peak prominence vs. all other offsets, excluding a ±2 s area round the peak
    keep = np.abs(lags - lags[i]) > int(2 / HOP)
    rest = vals[keep]
    z = (vals[i] - rest.mean()) / (rest.std() + 1e-9)
    return lags[i] * HOP, vals[i], z


def agreement(video_mask, cues, scale, offset):
    """Fraction of subtitle time during which speech is detected."""
    sm = cue_mask(cues, len(video_mask), scale, offset)
    return (video_mask & sm).sum() / max(sm.sum(), 1)


def local_offsets(video_pm, cues, scale, offset, window_s=300, search_s=20):
    """Re-measure the offset in consecutive windows of the movie."""
    n = len(video_pm)
    search = int(search_s / HOP)
    results = []
    t_end = cues[-1][1] * scale + offset
    t = max(0.0, cues[0][0] * scale + offset)
    while t < t_end:
        w_cues = [c for c in cues if t <= c[0] * scale + offset < t + window_s]
        if len(w_cues) >= 12:
            a = max(int(t / HOP) - search, 0)
            b = min(int((t + window_s) / HOP) + search, n)
            if b - a > 2 * search:
                seg = video_pm[a:b]
                sub = np.full(b - a, -1.0)
                for s, e, _ in w_cues:
                    x = int((s * scale + offset) / HOP) - a
                    y = int((e * scale + offset) / HOP) - a
                    sub[max(x, 0):max(min(y, b - a), 0)] = 1.0
                lags, vals = xcorr(seg, sub, search)
                i = int(np.argmax(vals))
                keep = np.abs(lags - lags[i]) > int(1.5 / HOP)
                z = (vals[i] - vals[keep].mean()) / (vals[keep].std() + 1e-9)
                results.append((t, t + window_s, lags[i] * HOP, z, w_cues))
        t += window_s
    return results


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(
        description="Check whether an .srt matches a video, and fix its delay if it can.")
    ap.add_argument("video")
    ap.add_argument("srt")
    ap.add_argument("-o", "--output", help="where to write the fixed subtitles "
                    "(default: <subs>.synced.srt next to the original)")
    ap.add_argument("--audio-track", type=int, help="audio track number, 0 = first "
                    "(default: English track if tagged, else first)")
    ap.add_argument("--max-offset", type=float, default=600,
                    help="largest delay to search, in seconds (default 600)")
    ap.add_argument("--piecewise", action="store_true",
                    help="for PARTIAL results, fix each part of the movie separately")
    ap.add_argument("--check-only", action="store_true", help="don't write any file")
    args = ap.parse_args()

    for p in (args.video, args.srt):
        if not os.path.isfile(p):
            sys.exit(f"not found: {p}")

    cues, enc = parse_srt(args.srt)
    if len(cues) < 20:
        sys.exit(f"only {len(cues)} subtitle lines could be read from {args.srt} - "
                 "is it really an .srt file?")

    duration, audio, fps = probe(args.video)
    if not audio:
        sys.exit("the video has no audio track, so timing can't be checked")
    track = pick_audio_track(audio, args.audio_track)
    tags = audio[track].get("tags", {})
    label = tags.get("language", "?") + (f" ({tags['title']})" if tags.get("title") else "")

    print(f"Video:     {os.path.basename(args.video)}")
    print(f"           {duration / 60:.1f} min, {fps:.3f} fps" if fps else
          f"           {duration / 60:.1f} min")
    print(f"           using audio track {track}: {label}"
          + (f"  [{len(audio)} audio tracks, pick another with --audio-track]"
             if len(audio) > 1 else ""))
    print(f"Subtitles: {os.path.basename(args.srt)}")
    print(f"           {len(cues)} lines, {fmt_time(cues[0][0])} -> {fmt_time(cues[-1][1])}"
          f", encoding {enc}")

    energy = speech_signal(args.video, track, duration)
    n = len(energy)
    coverage = cue_mask(cues, n).mean()
    vmask = speech_mask(energy, coverage)
    vpm = np.where(vmask, 1.0, -1.0)

    # global fit over every frame-rate ratio
    fits = []
    for name, scale in FPS_RATIOS.items():
        off, score, z = best_offset(vpm, cues, scale, args.max_offset)
        fits.append((z, name, scale, off, score))
    fits.sort(reverse=True)
    z, ratio_name, scale, offset, _ = fits[0]
    # a frame-rate change must clearly beat "no change" to be believed
    plain = next(f for f in fits if f[1] == "none")
    if ratio_name != "none" and z < plain[0] * 1.15:
        z, ratio_name, scale, offset, _ = plain

    before = agreement(vmask, cues, 1.0, 0.0)
    after = agreement(vmask, cues, scale, offset)
    chance = vmask.mean()

    print()
    print(f"Best fit:  delay {offset:+.2f} s, frame-rate change: {ratio_name}")
    print(f"           match confidence {z:.1f} (below 6 = unreliable)")
    print(f"           speech under subtitles: {before * 100:.0f}% as-is -> "
          f"{after * 100:.0f}% fixed  (random would be ~{chance * 100:.0f}%)")

    # ---- verdict
    last_sub = cues[-1][1] * scale + offset
    if z < 6 or after < chance + 0.03:
        print("\nVerdict:   WON'T WORK")
        print("           The subtitle timing doesn't follow this video's dialogue. Most likely")
        print("           it's for a different movie/episode, or the audio track is in a")
        print("           language whose dialogue differs a lot (try --audio-track).")
        if duration and abs(last_sub - duration) > 600:
            print(f"           Also: subtitles run to {fmt_time(cues[-1][1])}, "
                  f"video is {fmt_time(duration)} long.")
        return 2

    windows = local_offsets(vpm, cues, scale, offset)
    reliable = [w for w in windows if w[3] >= 5]
    drift = [w for w in reliable if abs(w[2]) > 0.5]

    if reliable and len(drift) >= max(2, 0.15 * len(reliable)):
        print("\nVerdict:   PARTIAL - the delay changes during the movie")
        print("           (subtitles were probably made for a different cut/edition)")
        for a, b, d, wz, _ in reliable:
            flag = "  <- off" if abs(d) > 0.5 else ""
            print(f"           {fmt_time(a)[:8]}-{fmt_time(b)[:8]}  extra delay {d:+6.2f} s{flag}")
        if not args.piecewise:
            print("           Re-run with --piecewise to fix each part separately.")
            return 1
        fixed = piecewise_fix(cues, scale, offset, windows)
    elif abs(offset) < 0.15 and ratio_name == "none":
        print("\nVerdict:   IN SYNC - these subtitles already match. Nothing to fix.")
        return 0
    else:
        print("\nVerdict:   FIXABLE - one constant correction fixes the whole file")
        fixed = [[s * scale + offset, e * scale + offset, body] for s, e, body in cues]

    if args.check_only:
        return 0
    out = args.output or re.sub(r"(\.[a-z0-9-]+)?\.srt$", "", args.srt, flags=re.I) \
        + ".synced.srt"
    if os.path.abspath(out) == os.path.abspath(args.srt):
        sys.exit("refusing to overwrite the original subtitle file; pick another -o")
    write_srt(out, fixed)
    print(f"           Wrote: {out}")
    return 0


def piecewise_fix(cues, scale, offset, windows):
    """Shift each cue by the local offset of its window (unreliable windows borrow
    the nearest reliable neighbour's offset)."""
    good = [(a, b, d) for a, b, d, z, _ in windows if z >= 5]
    fixed = []
    for s, e, body in cues:
        t = s * scale + offset
        d = min(good, key=lambda w: 0 if w[0] <= t < w[1] else
                min(abs(t - w[0]), abs(t - w[1])))[2] if good else 0.0
        fixed.append([t + d, e * scale + offset + d, body])
    return fixed


if __name__ == "__main__":
    sys.exit(main())
