# 🎬 srtsync

**Subtitles out of sync? This tells you in seconds whether your `.srt` file fits your movie, and fixes it if it can.**

You give it a movie and a subtitle file. It listens to where people actually talk in the movie, compares that with the subtitle timings, and tells you one of four things:

| You'll see | What it means | What happens |
|---|---|---|
| ✅ **IN SYNC** | The subtitles already fit perfectly | Nothing to do, just watch your movie |
| 🔧 **FIXABLE** | The subtitles are early or late, or made for a different frame rate | A fixed copy is saved next to your original |
| ⚠️ **PARTIAL** | Most of it fits, but parts drift (the subtitles were made for a different version of the movie, like an extended cut) | It shows which parts are off and can fix each part separately |
| ❌ **WON'T WORK** | These subtitles don't belong to this movie | Nothing is saved; find a different subtitle file |

Your original subtitle file is **never changed or overwritten**.

---

## Contents

1. [One-time setup](#1-one-time-setup)
2. [Check your subtitles](#2-check-your-subtitles)
3. [Understanding the result](#3-understanding-the-result)
4. [Extra options](#4-extra-options)
5. [Troubleshooting](#5-troubleshooting)
6. [How it works](#6-how-it-works)

---

## 1. One-time setup

You need three things: **Python**, **ffmpeg** (reads the movie's audio), and **NumPy** (does the math). Pick your system:

<details open>
<summary><b>🍎 macOS</b></summary>

1. Open the **Terminal** app (press `⌘ Space`, type *Terminal*, press Enter).
2. Install [Homebrew](https://brew.sh) if you don't have it. Paste this and press Enter:
   ```sh
   /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
   ```
3. Install Python and ffmpeg:
   ```sh
   brew install python ffmpeg
   ```
4. Install NumPy:
   ```sh
   pip3 install numpy
   ```
</details>

<details>
<summary><b>🪟 Windows</b></summary>

1. Install **Python** from [python.org/downloads](https://www.python.org/downloads/).
   On the first install screen, tick **"Add python.exe to PATH"**.
2. Open **PowerShell** (press the Windows key, type *PowerShell*, press Enter).
3. Install ffmpeg:
   ```powershell
   winget install ffmpeg
   ```
4. Install NumPy:
   ```powershell
   pip install numpy
   ```
5. Close PowerShell and open it again so it finds ffmpeg.

On Windows, type `python` wherever this guide says `python3`.
</details>

<details>
<summary><b>🐧 Linux (Ubuntu / Debian)</b></summary>

```sh
sudo apt install python3 python3-numpy ffmpeg
```
</details>

### Download srtsync

**Easiest:** click the green **Code** button at the top of this page → **Download ZIP**, then unzip it.

**Or with git:**
```sh
git clone https://github.com/abhisaar1089/srtsync.git
```

### Check the setup worked

```sh
python3 srtsync.py --help
```
If you see a help message, you're ready. (Run this from inside the `srtsync` folder, or see the tip below.)

---

## 2. Check your subtitles

```sh
python3 srtsync.py "path/to/movie.mkv" "path/to/subtitles.srt"
```

> 💡 **Don't type paths, drag them.** Type `python3 ` followed by a space, then **drag `srtsync.py` into the Terminal window**, add a space, **drag the movie in**, add a space, **drag the `.srt` in**, and press Enter. The Terminal fills in the full paths for you.

> 💡 **Names with spaces need quotes.** `"My Movie (2020).mkv"` works; `My Movie (2020).mkv` without quotes doesn't. Dragging files in handles this for you.

It takes about **5–30 seconds** for a full movie. Any video format ffmpeg can read works: `.mkv`, `.mp4`, `.avi`, `.mov` and more.

### Example

```sh
python3 srtsync.py "Inception.mkv" "Inception.srt"
```
```
Video:     Inception.mkv
           148.0 min, 23.976 fps
           using audio track 0: eng
Subtitles: Inception.srt
           1612 lines, 00:01:02,500 -> 02:21:30,100, encoding utf-8

Best fit:  delay -4.61 s, frame-rate change: none
           match confidence 17.2 (below 6 = unreliable)
           speech under subtitles: 46% as-is -> 56% fixed  (random would be ~44%)

Verdict:   FIXABLE - one constant correction fixes the whole file
           Wrote: Inception.synced.srt
```

**Then just use the new `Inception.synced.srt`** in your video player (VLC, IINA, MPV, Plex...) instead of the original.

> 💡 Most players auto-load subtitles named exactly like the movie. To have it load automatically, rename `Inception.synced.srt` to `Inception.srt` (move the old one somewhere else first).

---

## 3. Understanding the result

| Line | What it tells you |
|---|---|
| **delay** | How much the subtitles were shifted. `-4.61 s` means they were showing 4.6 seconds too late, so they were moved earlier. |
| **frame-rate change** | `none` is normal. Something like `23.976->25` means the subtitles were made for a version of the movie that runs at a different speed (common with European/PAL releases), so they slowly drift further off over the movie. srtsync corrects that too. |
| **match confidence** | How sure the tool is. **Above 10** = very sure. **6–10** = fairly sure. **Below 6** = it can't find a match. |
| **speech under subtitles** | How often someone is actually talking while a subtitle is on screen, before vs. after fixing. Higher after = better. |

### If you get ⚠️ PARTIAL

You'll see a list like this:
```
00:06:15-00:11:15  extra delay  +7.93 s  <- off
00:51:15-00:56:15  extra delay  -0.15 s
```
This means some scenes are in a different place in your video than in the version the subtitles were made for. Run it again with `--piecewise` to fix each part on its own:
```sh
python3 srtsync.py "movie.mkv" "subs.srt" --piecewise
```
Usually this works well, but subtitles right around a cut scene may still be slightly off. If it's bad, look for subtitles made for your exact release (the file name often says which: `BluRay`, `WEBRip`, `Extended`, `Director's Cut`...).

### If you get ❌ WON'T WORK

The timing doesn't match this movie's dialogue. Most likely:
- The subtitles are for a **different movie or episode** (check the file name).
- The movie has **several audio languages** and the tool picked the wrong one. See `--audio-track` below.
- It's a **very different cut** (e.g. TV version vs. theatrical).

The best fix is to download subtitles that match your file's release name.

---

## 4. Extra options

Add any of these to the end of the command.

| Option | What it does | Example |
|---|---|---|
| `--check-only` | Only tell me the verdict; don't save a file | `... --check-only` |
| `-o NAME.srt` | Save the fixed file under a name/place you choose | `... -o fixed.srt` |
| `--audio-track N` | Use a different audio language. `0` = first track, `1` = second... | `... --audio-track 1` |
| `--piecewise` | Fix each part separately (for ⚠️ PARTIAL) | `... --piecewise` |
| `--max-offset S` | Search for delays up to `S` seconds (default `600` = 10 minutes) | `... --max-offset 1200` |

**Dual-audio movies** (e.g. Hindi + English): the tool picks the English track automatically if it's labelled, and tells you which track it used plus how many there are. If the result looks wrong, try `--audio-track 1`.

---

## 5. Troubleshooting

<details>
<summary><b><code>command not found: python3</code></b></summary>

Python isn't installed or isn't on your PATH. Redo [step 1](#1-one-time-setup). On Windows, use `python` instead of `python3`.
</details>

<details>
<summary><b><code>ModuleNotFoundError: No module named 'numpy'</code></b></summary>

Run `pip3 install numpy` (Windows: `pip install numpy`).
</details>

<details>
<summary><b><code>ffprobe failed</code> or <code>No such file or directory: 'ffprobe'</code></b></summary>

ffmpeg isn't installed, or your terminal hasn't noticed it yet. Install it (step 1), then close and reopen the terminal.
</details>

<details>
<summary><b><code>not found: ...</code></b></summary>

The path to the movie or subtitle is wrong, usually because the name has spaces and no quotes. Drag the files into the terminal instead of typing them.
</details>

<details>
<summary><b><code>only N subtitle lines could be read</code></b></summary>

The file isn't a normal `.srt`. It may be another format (`.ass`, `.sub`, `.vtt`) renamed to `.srt`, or it may be empty or broken.
</details>

<details>
<summary><b>It says FIXABLE but the subtitles still look a bit off</b></summary>

Check the **match confidence**. If it's between 6 and 8, the movie may have long quiet or music-heavy stretches that make matching harder. Try another audio track with `--audio-track`, or find subtitles for your exact release.
</details>

<details>
<summary><b>My subtitles are inside the .mkv, not a separate file</b></summary>

srtsync only works on separate `.srt` files. You can pull built-in subtitles out with ffmpeg first:
```sh
ffmpeg -i movie.mkv -map 0:s:0 subs.srt
```
</details>

<details>
<summary><b>Weird characters (Ã©, â€™) in the fixed file</b></summary>

srtsync reads most encodings and always saves as UTF-8. If your player shows strange characters, set its subtitle encoding to **UTF-8**.
</details>

---

## 6. How it works

For the curious:

1. **Listen:** ffmpeg pulls out the movie's audio and keeps only the voice frequencies (300–3400 Hz). Every 10 ms gets marked as "speech" or "no speech".
2. **Read:** the subtitle file becomes the same kind of on/off timeline: "subtitle showing" or "not showing".
3. **Match:** the two timelines are slid against each other to find the delay where they overlap best. This is repeated for each common frame-rate conversion.
4. **Double-check:** the movie is split into 5-minute sections and each is checked on its own. If they all agree, one fix works for the whole file. If they disagree, the subtitles are for a different cut (⚠️ PARTIAL).
5. **Judge:** if no delay lines up clearly better than random, the subtitles don't belong to this video (❌ WON'T WORK).

Exit codes, for use in scripts: `0` = in sync or fixed, `1` = partial and not fixed, `2` = won't work.
