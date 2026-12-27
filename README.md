# MKV Toolkit

MKV Toolkit fixes audio tracks and cuts or trims Matroska (`.mkv`) files without
re-encoding the video. It can also convert, extract and burn subtitles, and it has
a command line for audio conversion and cropping.

With no arguments it opens a window where you choose files, set what to do, review
the jobs and run them. With arguments it works in the terminal.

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

The file is read from the program's own folder, not the current folder. A missing
or unreadable file falls back to the defaults shown in Settings.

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

`.mkvtoolkit_config.json` lives beside `mkvtoolkit.exe` and holds the FFmpeg and
FFprobe paths. The window's Settings panel edits and saves that file. The command
line reads the same file. The program never writes anywhere else.
