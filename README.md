# MKV Toolkit

MKV Toolkit fixes audio tracks and cuts or trims Matroska (`.mkv`) files without
re-encoding the video. It can also convert, extract and burn subtitles, and it has
a command line for audio conversion and cropping.

With no arguments it opens a window where you choose files, set what to do, review
the jobs and run them. With arguments it works in the terminal.

The window has two pages. **Convert** starts both groups on **Make it play on my TV**:
the audio and subtitles your TV cannot play become E-AC-3 and SRT, the rest stay as
they are. You can also leave a group as it is, or choose one of the audio or subtitle
actions the original had. **Extract** writes separate subtitle files, so the audio
group is greyed out. **Crop** cuts a time range without re-encoding the video. The
details card marks each track your TV does not play.

In **Crop**, **Fast, starts at a keyframe** copies the streams and may begin a
little before the chosen start; under the times it says where the cut really
starts and offers **Start there**, and the timeline marks that place. **Exact,
encodes the video again** re-encodes the film video with HEVC NVENC (with its own
CQ field and HDR10 mastering data put back afterwards) so the cut begins at the
wanted time. It is available only when a video track is kept.

In **Burn** settings, **Preview** shows one frame with the chosen subtitle on it
before the long encode. Earlier and Later step to the neighbouring subtitles,
closing cancels the look, and HDR films are shown in SDR colours with a note
that says so.

**Browse Files**, dropping video files or folders, and **Add** gather any number of
files. The first is probed, and at most 2000 files are added at a time. The queue shows
from the first file on: each row can be removed with its ✕, **Clear** empties the list,
**Retry** checks and runs only the failed, cancelled or never-run files again, and
**Open folder** shows the selected or last completed output in Explorer. These controls
are off while a check or run is in progress.

While a run proceeds the progress reads the job count, percentage, time left and speed,
and the taskbar button shows the same progress. When a run ends while the window is
not in front, the button flashes and a notification says how many files completed and
failed (not for a cancelled or dry run); clicking it brings the window back.

In Settings, outputs go beside the source by default, or into a chosen folder. If an
output already exists, the job is skipped or gets the next free number such as
`Film.fixed (2).mkv`; overwriting is never offered. RESULT, Review, the queue and the
log show where the output goes, and a missing folder is only a warning on Save.

## What it needs

- **FFmpeg and FFprobe.** Audio conversion, cropping, subtitle work and probing use
  them. Burning subtitles encodes video with HEVC NVENC, so it needs an NVIDIA GPU
  supported by your FFmpeg build. A plain FFmpeg build works for everything else.
- **MKVToolNix** (optional). After burning a subtitle into an HDR10 file, `mkvpropedit`
  writes back mastering and light-level data that FFmpeg drops. It is looked for
  beside FFmpeg, in a `mkvtoolnix` folder beside it, and in the default MKVToolNix
  install folder. Without it, the log says the data was lost.
- **Windows 10 or 11** (x64).

FFmpeg is not bundled. Set its path (and FFprobe's) in Settings, or write them in
`.mkvtoolkit_config.json` beside the program:

```json
{
  "ffmpeg": "C:\\Tools\\ffmpeg.exe",
  "ffprobe": "C:\\Tools\\ffprobe.exe"
}
```

For a plain copy the file is read from the program's own folder, not the current
folder; an installed copy reads it from `%APPDATA%\MKV Toolkit\`. A missing or
unreadable file falls back to the defaults shown in Settings.

## Building

Requirements: Blood 0.0.21, Clang 16+ with the Windows SDK, and Python 3.

```sh
blood check --all-errors
blood lint
blood test
blood build app.main -o out/mkvtoolkit.exe --release
python tools/icon.py
python tools/finish.py out/mkvtoolkit.exe "MKV Toolkit" "0.1.0"
```

`tools/check.sh` runs the checks, lint, tests, release build, `finish.py` and a
quick `--help` check of the finished program. `tools/icon.py` regenerates
`tools/mkvtoolkit.ico` from the palette of `app/skin.blood`.

## Releases

Publishing a release is the owner's decision. The program reads the list of packages from the
latest GitHub release of `stefvvn/mkvtoolkit`:

```text
https://github.com/stefvvn/mkvtoolkit/releases/latest/download/releases.win.json
```

To make one, from a clean `main` that passes `bash tools/check.sh`, pick the next version and run:

```sh
bash tools/pack.sh 0.1.0 dist/0.1.0
```

The script builds and finishes `app`, copies `vcruntime140.dll` from the Visual Studio
redistributable, and runs Velopack's `vpk` (from `PATH`, or from the NuGet cache through `dotnet
tool exec`). `dist/0.1.0/release` then holds the three files that are published:

- `MKVToolkit-Setup.exe`, the installer (per user, no administrator rights, Start menu entry)
- `MKVToolkit-0.1.0-full.nupkg`, the package for an installed copy
- `releases.win.json`, the feed the app reads

Builds are unsigned, so SmartScreen warns. FFmpeg is not packed. A plain `mkvtoolkit.exe` still
works from any folder. Publishing means tagging the commit `v0.1.0`, creating a draft GitHub
release with those three files and the note "This update is unsigned.", and publishing it as the
latest release. Nothing in this repository publishes, tags or uploads by itself.

An installed copy lives in the Velopack folder and keeps its settings in
`%APPDATA%\MKV Toolkit\.mkvtoolkit_config.json`, so an update does not replace them. A copy that
was not installed keeps `.mkvtoolkit_config.json` beside the exe. Uninstalling removes the program
and the `%APPDATA%\MKV Toolkit` folder, and nothing else. Velopack starts the program with
`--veloapp-…` around an install; those arguments end the program at once with code 0.

## Command line

```text
mkvtoolkit audio <mkv> [-n|--dry-run]
mkvtoolkit crop <mkv> <start> <end> [-n|--dry-run]
```

`audio` lists the audio tracks, asks which action to take (1–6, or 0 to exit), and
converts or rearranges them to `.fixed.mkv` beside the source. Action 5 asks which
track to keep. If there is nothing it can convert, it says so and exits 0.

`crop` cuts the range from `start` to `end` into
`<name>.crop_<start>_<end>.mkv` beside the source, replacing `:` with `-` in the
name. `-n` / `--dry-run` prints the FFmpeg command without running it.

An output that already exists is never overwritten. That, a missing file, an invalid
choice and a failed FFmpeg exit 1; wrong usage exits 2. Output is UTF-8.
Use `-h` or `--help` on the program or either command.

## Where the settings are

A plain copy keeps `.mkvtoolkit_config.json` beside `mkvtoolkit.exe`; an installed
copy keeps it in `%APPDATA%\MKV Toolkit\.mkvtoolkit_config.json`, so an update does
not replace it. The file holds the FFmpeg and FFprobe paths, under `tv` the video,
audio and subtitle formats your TV plays, under `output` the output folder and
whether taken names get a number, and under `window` what the window remembers: the
page, the audio and subtitle actions, the burn CQ, the crop kind and CQ, the details
and console state, and the window's size, place and maximised state, with the time
of the last update check. Files, chosen tracks, times and Dry Run are never
remembered. Every value that is missing or damaged falls back on its own; a saved
place that is too small or on no screen is not used. It is written when the window
closes and by Save & Apply; Reset to Defaults leaves the saved place alone, and
typed paths that were not saved are not written on closing. Programs found on the
PATH on a new computer are used but not saved until Save & Apply.

The window's Settings panel edits and saves that file: tick what your TV can play
(E-AC-3 is always on because that is what the app makes). Unknown or damaged `tv`
and `output` values fall back on their own (the TV formats to the starting set, an
LG C5 with the Plex client). A file written by the original is still read, and the
original ignores the `tv`, `output` and `window` keys. The command line reads the
same file. The program never writes anywhere else.

## Updates

The version appears in Settings under Updates. At the start an installed copy asks
GitHub once a calendar day for
`https://github.com/stefvvn/mkvtoolkit/releases/latest/download/releases.win.json`;
a plain copy does not ask by itself. A newer version is offered as a small button in
the header and in Settings. **Check for updates** asks for that same list at once and
says when there is nothing newer or why the check failed. Nothing is downloaded until
**Update to …** is clicked; then the full package is fetched from the GitHub release,
its size and SHA-256 are checked, and `Update.exe` applies it and starts the program
again. During a run the update buttons are off. The requests carry only the user
agent `MKV-Toolkit`, use HTTPS, and send nothing about your files or computer.
