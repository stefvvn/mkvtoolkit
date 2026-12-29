# MKV Toolkit

MKV Toolkit makes a Matroska (`.mkv`) film play on a TV that cannot play its
sound. It converts the sound tracks that do not play to E-AC-3, keeps or
converts the subtitles, and can cut the film. The picture is copied without
loss unless you burn a subtitle into it or ask for an exact cut, which encodes
the picture again. The original file is never changed: the toolkit always writes
new files and never overwrites one that is already there.

![The Shelf layout with films in groups](docs/shelf.png)

With no arguments the program opens a window. With arguments it works in the
terminal as a command line (see below).

## The two layouts

Both layouts show the same films and the same plans. Change the layout in
**Settings**, in the first card, **Layout**. The choice is remembered at once.

- **Shelf** shows films as cards with a picture, badge, length, name and a short
  line. A card's ✕ takes the film off the list and leaves the file alone. Press a
  card to open the film's page: picture, title, what will happen, the cut strip,
  and the sound and subtitle tracks side by side.
- **Workbench** shows the films in a list on the left and the selected film's
  table on the right: what is in the film, what will be in the new file, the
  cut strip, and the switch between **For my TV** and **My own**.

![One film on its page in the Shelf layout](docs/film.png)

![One film in the Workbench layout](docs/workbench.png)

## Films and their plans

Press **+ Add films** or drop files and folders onto the window. A right click on a
film opens its menu. Up to 2000 films
can be added at once. Films are grouped in this order:

- **Needs converting**: changed by hand, or something can be done and nothing
  stops it.
- **Already plays on your TV**: nothing to do and no warning.
- **Left out**: unreadable, cannot be repaired, or something such as an existing
  output gets in the way. The card says why.
- **Reading**: not read yet.

Every film starts with a plan of its own for **my TV**: tracks your TV cannot play
become E-AC-3 or SRT; everything else stays as it is. You can change any track.

### Sound tracks

For each sound track you can choose:

- **Keep**: copy the track as it is.
- **Convert to E-AC-3**: make an E-AC-3 track. Mono stays mono at 128 kbps,
  stereo stays stereo at 256 kbps, and everything else becomes 5.1 at 640 kbps.
- **Keep and add E-AC-3** (Both): keep the original and add the converted track.
- **Remove**: leave the track out.

A track that is already E-AC-3 is only offered Keep or Remove. The ★ marks the
track a player starts with. There is one ★ for sound and at most one for
subtitles; moving a ★ is a change of its own. With Both, the converted track
gets the sound's ★.

### Subtitles

For each subtitle track you can choose:

- **Keep**: copy the subtitle as it is.
- **Convert to SRT**: for text subtitles.
- **Burn into the picture**: at most one subtitle can be burnt into a film. The
  picture is encoded again, and the other subtitles stay in the film unless you
  remove them. While Burn is chosen, **Preview** shows one frame with the
  subtitle on it; **Earlier** and **Later** step to the neighbouring subtitles.
  HDR films are shown in SDR in the preview, with a note. Burning needs a
  picture and works for text and image subtitles ffmpeg knows.
- **Keep and save as a file**: saves the subtitle beside the film (or in the
  chosen folder) and keeps it in the film too. ASS and SSA are saved as `.ass`
  as they are; SRT, WebVTT and mov_text as `.srt`; PGS as `.sup`; DVD and DVB as
  `.mks`. Other codecs do not offer this.
- **Remove**: leave the track out.

### Cutting and the picture

The cut strip has two grips and fields for the start and end. Drag a grip or
type a time; **Whole film** clears the cut. There are two kinds of cut:

- **Fast** copies the streams and starts at the keyframe before the chosen
  start, so it may begin a little earlier. The strip's second line says where it
  really starts and offers **Start there**.
- **Exact** encodes the picture again so the film starts at the wanted time. It
  has its own quality field (CQ, default 15), keeps HDR10 mastering data where
  ffmpeg drops it by using `mkvpropedit` when available, and warns when Dolby
  Vision data would be lost.

A burnt subtitle always makes the cut exact, since the picture is encoded
anyway. The film's menu has **Leave the picture out** for a film without picture;
that can be useful for a sound-only or subtitle-only file.

### Using one choice for other films

**Use for all films** in the footer carries the open film's choices to the other
films on the list. Tracks are matched by language, title, codec and channels, not
just by their number. A choice that cannot be done with another film's codec
falls back to what **my TV** gives that track. A cut is not carried over; every
film keeps its own.

## Converting

The go key in the footer says **Convert 3 films**, or **Convert this film** on a
film's page, or **Save the subtitles** when only subtitle files will be saved.
Press it to start; there is no review step, since every card already says what
will happen. During a run the films show **Waiting**, **Running** and progress,
then **Done** or **Failed** (with the reason). **Cancel** stops the run and
deletes partial outputs. A failed film can simply be converted again.

One worker converts and updates; a second worker gathers, reads films, takes
pictures, finds keyframes and makes the burn preview, so adding, reading and
looking at films keeps working during a run. **More** (⋯ in the bar) has **Show
the commands**, **Show the log** and **Take all films off the list**. A command
never overwrites a file that is already there: the output is skipped or gets the
next free number, depending on the setting in **Settings**.

## Where files go

The footer's where-key chooses **Beside each film** (the default), the chosen
folder, or **Choose a folder…**. The choice is remembered. In **Settings**, **If
the new file is there already** chooses **Skip** or **Add a number**; overwriting
is never offered.

Output names:

| Plan | Name |
| --- | --- |
| made as my TV needs it | `Film.tv.mkv` |
| with a burnt subtitle | `Film.burned.mkv` |
| changed otherwise | `Film.edit.mkv` |
| only a cut | `Film.crop_<start>_<end>.mkv` (`:` becomes `-`) |
| any of the first three with a cut | `Film.tv.crop_<start>_<end>.mkv`, etc. |
| a saved subtitle | `Film.eng.srt`, a second English one `Film.eng.2.srt`, one without a language `Film.track1.srt` |

## What it needs

- **FFmpeg and FFprobe** for probing, sound conversion, cutting, subtitles and
  pictures. Burning subtitles and an exact cut encode the picture with HEVC
  NVENC, so they need an NVIDIA GPU supported by your FFmpeg build. A plain
  FFmpeg build works for everything else.
- **MKVToolNix** (optional): after burning a subtitle into an HDR10 film,
  `mkvpropedit` writes back mastering and light-level data that FFmpeg drops. It
  is looked for beside FFmpeg, in a `mkvtoolnix` folder beside it, in the
  MKVToolNix folders under Program Files and Program Files (x86), then on
  `PATH`. Without it, the log says the data was lost.
- **Windows 10 or 11** (x64).

FFmpeg is not bundled. Set its path and FFprobe's in **Settings**, or write them
in `.mkvtoolkit_config.json`:

```json
{
  "ffmpeg": "C:\\Tools\\ffmpeg.exe",
  "ffprobe": "C:\\Tools\\ffprobe.exe"
}
```

A plain copy reads `.mkvtoolkit_config.json` beside `mkvtoolkit.exe` (not in the
current folder); an installed copy keeps it in
`%APPDATA%\MKV Toolkit\.mkvtoolkit_config.json`, so an update does not replace
it. If `APPDATA` is unavailable, the installed copy uses the file beside the
program. The window and command line both keep explicit tool paths and look
for unconfigured tools at their default locations and on `PATH`. If discovery
fails, the window opens Settings. Saving the window layout keeps any paths you
entered and leaves automatically discovered paths out of the file. Settings
writes replace the previous file atomically.

## Settings

**Settings** (⚙ in the bar) holds:

- **Layout**: Shelf or Workbench.
- **TV formats**: tick what your TV plays. Video: H.264, HEVC, AV1, VP9,
  MPEG-2, Dolby Vision. Audio: AAC, AC-3, MP3, DTS, TrueHD, FLAC, Opus, PCM (all `pcm_*`),
  Vorbis; E-AC-3 is always on because that is what the app makes. Subtitles:
  SRT, ASS/SSA, PGS, DVD. The starting set is for an LG C5 with the Plex
  client; anything not ticked is treated as unsupported. Changes to the TV
  formats give every film a new plan unless you changed that film by hand.
- **Output**: whether a taken name is skipped or gets a number, and the folder
  choice is in the footer.
- **Paths**: FFmpeg and FFprobe, with Browse and Verify checks.
- **Updates**: the version, check and update controls.

The file also remembers the window's place, size and maximised state, and the
layout. Files on the list, chosen tracks, times and CQ are not remembered.
Values that are missing or damaged fall back on their own; a saved place that is
too small or on no screen is not used. A file written by version 0.1.0 is still
read.

## Updates

The version is shown in Settings under Updates. An installed copy checks GitHub
once a calendar day for the release feed at
`https://github.com/stefvvn/mkvtoolkit/releases/latest/download/releases.win.json`;
a plain copy does not check by itself. A newer version is offered in the bar and
in Settings. **Check for updates** asks at once and says when there is nothing
newer or why the check failed. Nothing is downloaded until **Update to …** is
clicked. The app downloads the package to a temporary file, verifies its size
and SHA-256, then starts `Update.exe` to install it and restart the program.
Packages over 256 MiB are rejected. If the updater cannot start, the window
stays open and shows the error.
Updates are off during a run. Requests use HTTPS and carry only the user agent
`MKV-Toolkit`; they send nothing about your files or computer.

## Command line

```text
mkvtoolkit audio <mkv> [-n|--dry-run]
mkvtoolkit crop <mkv> <start> <end> [-n|--dry-run]
```

`audio` lists the sound tracks, asks which action to take (1–6, or 0 to exit),
and converts or rearranges them to `.fixed.mkv` beside the source. Action 5 asks
which track to keep. If there is nothing it can convert, it says so and exits 0.

`crop` cuts the range from `start` to `end` into
`<name>.crop_<start>_<end>.mkv` beside the source, replacing `:` with `-` in the
name. `-n` / `--dry-run` prints the FFmpeg command without running it.

An output that already exists is never overwritten. That, a missing file, an
invalid choice and a failed FFmpeg exit 1; wrong usage exits 2. Output is UTF-8.
Use `-h` or `--help` on the program or either command.

## Installing and uninstalling

Run `MKVToolkit-Setup.exe`. It installs for the current user without
administrator rights, adds a Start menu entry, and keeps settings in
`%APPDATA%\MKV Toolkit`. The installer is unsigned, so Windows SmartScreen may
warn. A plain `mkvtoolkit.exe` also works from any folder. Uninstalling removes
the program and its settings folder, and nothing else.

## Building from source

Requirements: Blood 0.0.21, Clang 16 or newer with the Windows SDK, and Python 3.

```sh
blood check --all-errors
blood lint
blood test
blood build app.main -o out/mkvtoolkit.exe --release
python tools/icon.py
python tools/finish.py out/mkvtoolkit.exe "MKV Toolkit" "0.2.2"
```

`bash tools/check.sh` runs the checks, lint, all tests, the release build,
`finish.py` and a quick `--help` check of the finished program.
`python tools/icon.py` regenerates `tools/mkvtoolkit.ico` and
`app/icon_data.blood`; `python tools/fill.py` regenerates the fill texture.
`python tools/samples.py <folder>` makes nine small sample MKVs for tests, and
`python tools/shots.py --out <folder>` draws the gallery and window pictures.
`python tools/golden.py --write` regenerates the golden test data from
`reference/mkvtoolkit.py`.

## Releases

Publishing a release is the owner's decision. The program reads the release feed
from GitHub at `stefvvn/mkvtoolkit`. To make one, set `APP_VERSION` in
`app/update.blood` to the release version, update the version in this README's
build and release examples, and commit both on `main` with a clean working tree.
For example, to build and check 0.2.2 run:

```sh
python tools/release.py 0.2.2
```

Without `--publish` the script changes nothing in git and uses no network. It
checks that the working tree is clean, the branch is `main`, `APP_VERSION` and
this README name the version, the tag `v0.2.2` does not exist yet, and every
commit since the last tag has the author and committer from git's config with a
no-reply address and no `Co-Authored-By` line. It runs `tools/check.sh` and
`bash tools/pack.sh 0.2.2 dist/0.2.2` with Git's own bash. Then it checks that
`dist/0.2.2/release` holds exactly:

- `MKVToolkit-Setup.exe`, the installer (per user, no administrator rights,
  Start menu entry)
- `MKVToolkit-0.2.2-full.nupkg`, the package for an installed copy
- `releases.win.json`, the feed the app reads

It also checks that the feed names the version with the right package size and
hashes, and that the package holds both licence files. Finally it prints what
`--publish` would do. `--skip-build` uses the files already in `dist/0.2.2`
instead of running the check and pack scripts. The pack script builds and
finishes `app`, includes both licence files, copies `vcruntime140.dll` from the
Visual Studio redistributable, and runs Velopack's `vpk` (from `PATH`, or from
the NuGet cache through `dotnet tool exec`).

`python tools/release.py 0.2.2 --publish` asks you to type the version again
(unless `--yes` is given), checks that `origin/main` is an ancestor of `HEAD`,
tags the commit `v0.2.2`, and pushes `main` and the tag together with
`git push --atomic`. It creates a draft GitHub release for
`stefvvn/mkvtoolkit` with the UTF-8 notes from `--notes FILE` plus the line
"This update is unsigned.", uploads the three files, compares the size and
SHA-256 GitHub reports, publishes the release as the latest, and downloads the
three files without credentials to compare their SHA-256 with the local ones.
The token comes from `git credential fill` for `https://github.com`; it is only
sent to `api.github.com` and `uploads.github.com`, is not carried across
redirects, and is never printed or written to a file. If a step fails, the
script says what was done already and how to go on; running it again continues
with the same tag, draft release and uploaded files instead of making
duplicates.

Builds are unsigned, so SmartScreen warns. FFmpeg is not packed, and nothing
leaves this computer without `--publish`. Velopack starts the program with
`--veloapp-…` around an install; those arguments end the program at once with
code 0.

## Licences

MKV Toolkit is available under the [MIT licence](LICENSE).

Parts of this program are adapted from Phial (formerly Vial) under the MIT
licence; the notices are in [LICENSE-THIRD-PARTY.md](LICENSE-THIRD-PARTY.md).
FFmpeg and MKVToolNix are not bundled and are used under their own licences.