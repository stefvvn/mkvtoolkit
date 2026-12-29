# MKV Toolkit in Blood: the spec

Port `reference/mkvtoolkit.py` (3637 lines: a Tkinter window, a command line, a wrapper around ffmpeg) to a native
[Blood](https://blood-lang.org) program, and keep every feature.

The work is cut into tasks T1 to T23 that can each be given to a subagent. Section 8 has their order.

**The window is being designed anew.** `spec/redesign.md` has the requirements and tasks T24 to T35; where it differs from this file, it wins.
`spec/improvements.md` (N1 to N21, 2026-12-29) holds later changes and wins where it differs from this file.

**How to read this**

- `py:123-145` means those lines of `reference/mkvtoolkit.py`. **The original is the authority** for texts, order and
  edge cases. This spec says what to build and where to depart from it, and does not repeat every string.
- Section 3 lists the only departures allowed. Anything else that differs is a bug.
- Section 4 (facts) was measured on this computer on 2026-12-27. Do not research it again.

| Section | Content |
| --- | --- |
| 1 | What is built, and the layout |
| 2 | Requirements, with ids to audit against |
| 3 | Departures from the original |
| 4 | Facts already proven |
| 5 | Interfaces between the tasks |
| 6 | Rules for every subagent |
| 7 | Tasks |
| 8 | Order, and how to delegate |

---

## 1. What is built

**What it is for:** the owner's television plays the results directly. So whatever the app encodes must be a format televisions decode
themselves: audio is E-AC-3 up to 5.1, never FLAC, DTS, TrueHD or Opus; video is HEVC 4:2:0 in 8 or 10 bit. Keep this in mind for
every new idea.

One program, `out/mkvtoolkit.exe`. Without arguments it opens the window. With arguments it is the command line.

| Package | Content | May do |
| --- | --- | --- |
| `media` | Probe model, texts and numbers, plans, ffmpeg command lines, output names, job checks, result summary, argument parsing | Nothing outside itself: no files, no processes, no window. Whether a file exists is passed in |
| `win` | Win32: file dialogs, clipboard, dropped files, console, faster wheel | Foreign functions only here |
| `app` | Config, the ffmpeg runner, the worker, `State`, the view, `main`, the command line | Everything else |

```
workspace.blood
media/  types text probe plan command burn outputs jobs summary argv   (+ *_tests.blood, golden_data_tests.blood)
win/    api com sdk dialog clipboard window console                    (+ *_tests.blood)
app/    types config run work state skin tips parts timeline
        view pages modals main cli                                     (+ *_tests.blood)
tools/  golden.py finish.py samples.py shots.py check.sh
reference/mkvtoolkit.py      the original, never edited
spec/   contract/ probes/ harness.py    (starting points, see 5 and 4)
```

---

## 2. Requirements

Each id is checked by T11. "Golden" means compared with output of the Python original (T1 makes the data).

### Configuration

- **C1** `.mkvtoolkit_config.json` beside the program; keys `ffmpeg`, `ffprobe`; indent 2; UTF-8. `py:37-69`
- **C2** A missing file, unreadable JSON, or a missing or empty key gives the default path (`py:37-38`). A failed write
  is ignored.
- **C3** A config written by the original is read as it is, and the other way round.

### Reading a file

- **P1** `ffprobe -v error -print_format json -show_streams -show_format <file>`. `py:106-118`
- **P2** Loading fills: file line, count, details card, crop streams, timeline, open track pickers, summary; and resets the
  progress. `py:1405-1429`, `py:2670-2716`
- **P3** A failed probe shows the alert "Probe Error", clears the details, and sets the status "Error probing file".

### Planning and commands (golden, exact)

- **M1** Durations, times, sizes, codec names, languages, titles, channel layouts. `py:195-309`, `py:1000-1006`
- **M2** `plan_audio_streams`, all seven choices. `py:312-370`
- **M3** `plan_subtitle_streams`. `py:435-465`
- **M4** The builders for audio, combined, subtitle, remove, extract, crop: the same arguments in the same order.
  `py:373-529`, `py:897-905`. Lines 532-690 are commented out and are not ported.
- **M5** The burn builders and HDR flags, word for word first; T10 changes them afterwards. `py:699-891`
- **M6** Output names. `py:1861-1876`
- **M7** Job checks: every skip reason, their order of precedence, the Dolby Vision warning. `py:2774-2862`
- **M8** The RESULT text for every tab, action and dry run. `py:1732-1859`

### Running

Later changes: `spec/improvements.md` N1 to N4, N17 and N18 (part files, staying awake, closing question, failure reasons and logs, reading four at a time, one film after another).

- **R1** Jobs run one after the other in the order of the list. Skipped ones are passed over. Each file is probed again
  when its turn comes. `py:3056-3526`
- **R2** Every log line, status text, job state and closing message is as in the original (golden transcript).
- **R3** ffmpeg's stderr is logged line by line as it comes; `\r` ends a line too; blank lines are dropped. `py:173-185`
- **R4** `time=HH:MM:SS.cc` drives the percentage. For crop, 100 % is the segment. Extraction has none. `py:121-130`
- **R5** Dry run starts no ffmpeg, writes no file, logs the command and "DRY RUN", and opens the console. `py:153-158`,
  `py:2954`
- **R6** Cancel kills ffmpeg at once. The running job becomes Cancelled, the waiting ones "Not run". `py:2967-2987`,
  `py:3009-3017`
- **R7** An ffmpeg error fails that job and the next one still runs. A failure opens the console.
- **R8** The closing line counts completed, skipped and failed. `py:2988-2999`
- **R9** The window answers during all of this. Closing it ends the program and ffmpeg.

### The window

- **W1** 820 x 780, at least 700 x 650, title "MKV Toolkit". Order from the top: header, file row, details, file list,
  tabs, RESULT, dry run and buttons, progress, console, status bar. `py:1534-1700`
- **W2** File row: Browse Files (several files), file line with the full paths as tip, count, Details, ⚙.
- **W3** Details card with icons, ★ for default, "HDR", "EAC3 candidate", "Convert to SRT". Open at the start. `py:1338-1390`
- **W4** File list, only with more than one file: Source, Tracks, Output, Status, coloured by state; picking a row shows
  its detail line. `py:1575-1602`, `py:2743-2772`
- **W5** Tabs in this order: Audio, Crop, Subtitle, Combined. Changing tab renames the Process button, and clears the
  jobs when a run was made in another tab. `py:1702-1713`
- **W6** Audio tab: seven actions with tips; the track picker for actions 5 and 7. `py:1879-1981`
- **W7** Crop tab: start, end, segment duration or its warning, timeline, stream checkboxes. `py:2367-2488`
- **W8** Timeline: two handles, ticks and labels, a press anywhere moves the nearest handle, handles stay 1 s apart, and it
  follows the text fields both ways. `py:1009-1263`
- **W9** Subtitle tab: six actions; picker for "keep one"; burn settings (CQ, notes, picker). `py:2491-2667`
- **W10** Combined tab: audio and subtitle actions, both pickers, burn settings. `py:1985-2232`
- **W11** Track pickers start with nothing chosen, and again whenever a file is loaded or the action is picked.
- **W12** Dry run, Show/Hide console, Copy Command, Process, Cancel: enabled exactly when the original enables them; "⏳
  Processing…", "✅  Done!" for 2 s, "✅  Copied!" for 1.5 s. `py:2938-2956`, `py:3000-3049`
- **W13** Progress `i/n · pct %`, only while running.
- **W14** Settings: both paths, Browse…, Save & Apply, Verify Paths, Reset to Defaults, note line, drag and drop state.
  `py:2234-2335`
- **W15** Review before every run: heading, all jobs, "Run n file(s)", Cancel. `py:2864-2904`
- **W16** Alerts: Probe Error, No file, No ready files. `py:2867`, `py:2910`. ("No Command", `py:3049`, cannot be reached: the
  button is off then.)
- **W17** Dropping a file: ignored while processing; the first file counts; `.mkv .mp4 .avi .ts`, else the status "Dropped
  file is not a supported video format." `py:2348-2364`
- **W18** Every tooltip of the original.
- **W19** Reachable by keyboard: Tab, Space/Enter, arrows in choices, Escape closes what is on top.

### Command line

- **L1** `audio <mkv> [-n|--dry-run]`: list of tracks, menu 1-6 and 0, "5" asks for a track. `py:3537-3584`
- **L2** `crop <mkv> <start> <end> [-n|--dry-run]`. `py:3587-3595`
- **L3** `-h`/`--help` for the program and each command, exit 0. Wrong usage: message on stderr, exit 2. Program name
  `mkvtoolkit`.
- **L4** Missing file "❌ File not found", exit 1. Nothing to convert: exit 0. Invalid choice: exit 1.
- **L5** Accents and symbols are right in Windows Terminal, in the old console, and when piped (UTF-8).

### New features

Wanted by the owner on 2026-12-27. The original has none of them. Each starts out so that the app does what the original does until
the user chooses otherwise. Built after T11a. The command line stays as it is.

- **F1** Crop says where a cut really starts, and can cut exactly.
- **F2** Speed and time left while running.
- **F3** Preview of a burn: one frame with the subtitle on it, before the long encode.
- **F4** Output folder, and what happens when the output exists.
- **F5** The last tab, choices and window size come back.
- **F6** An installer, and updates from inside the app, as Phial has them.

Also agreed on 2026-12-27, after the owner said that the original was written haphazardly. These do change what the app does at the
start, and go before W5, W6, W9, W10 and W17 where they differ. What the original could do must stay possible. Later changes: `spec/improvements.md` N1 to N21.

- **F7** "Make it play on my TV": the formats the TV plays are set once; each file shows what will not play; one choice repairs exactly that.
- **F8** A chosen track is found again in the other files by its language, not by its number.
- **F9** Several files or whole folders can be dropped and added.
- **F10** A queue: add, remove, clear, retry what failed; progress on the taskbar and a notification at the end.
- **F11** Every output is checked against what was asked for, and free space before a start.
- **F12** Bit rates that fit the channels.
- **F13** Two pages, Convert and Crop, instead of four tabs.

---

## 3. Departures from the original

The owner confirmed **D1** and **D2** on 2026-12-27. The others are defaults that stand unless the owner says otherwise.

| Id | Original | Port | Why |
| --- | --- | --- | --- |
| **D1** | Burning fails for several common files (see 4) | Ported word for word, then repaired by T10 | Otherwise the feature stays broken |
| **D2** | Light Tk palette | Phial's glass components in the Astral look, one theme, no textures or mist. The redesign adds the texture of what is filled | Reuse was offered; the components are made for dark glass |
| **D3** | "📊 Size: …" never appears: it is given paths, not sizes | Real sizes, in the places the original meant it (`py:3131`, `3205`, `3224`, `3268`) | Bug |
| **D4** | ffprobe's output is read as cp1252, so accented and Asian titles are garbled, also in the output file | UTF-8 | Bug |
| **D5** | The copied command has no quotes, so it breaks at the space in `E:\DoVi Scripts\…` | Arguments with spaces are quoted when copied. The log line stays as it was | Bug |
| **D6** | Probing and checking jobs freeze the window | Done by the worker; Process says "⏳  Checking…" meanwhile, and Cancel works | R9 |
| **D7** | Drag and drop only with tkinterdnd2 | Always there; no line about it is needed | Native |
| **D8** | Settings, review and alerts are windows of their own | Panels over the page | One window, testable |
| **D9** | Console text can be selected | A "Copy log" button copies all of it. No selecting | The toolkit has no read-only multi-line text |
| **D10** | List shows one row and scrolls | Up to four rows, then it scrolls | One row hides the queue |
| **D11** | A stream without `codec_name` fails the whole file | It is shown as "?", and copied. Extract leaves it out, since no file can be written for it; if nothing is left: "No extractable subtitles" | Robustness |
| **D12** | CLI: tracebacks for a failed ffmpeg or a bad track number; a track out of range makes a file without audio | One "❌ …" line, exit 1 | Robustness |
| **D13** | Time fields take `nan`, `inf`, `1_0` | Not a time. A duration of `inf`, or one beyond what Python can count, reads "N/A" | `inf` crashes the original |
| **D14** | Colour emoji | The same symbols in one colour | The toolkit draws them so |
| **D15** | Closing the window leaves ffmpeg running | It is killed | No stray processes |
| **D16** | Paths with `/` from the file dialog | `\` everywhere | Native |
| **D17** | Burning promises "HDR10 metadata is preserved", which is often untrue | True: `mkvpropedit` writes back what ffmpeg drops (T12). Without MKVToolNix the log says that the data was lost | The owner asked for it on 2026-12-27 |
| **D18** | A cancelled or failed run leaves its partial file, which later counts as "Output already exists" | The worker deletes the output of a command that did not end well, but only one it started itself after seeing that no such file was there | Otherwise the next try is skipped |
| **D19** | DVD and DVB subtitles are extracted as `.sup`; ffmpeg fails and leaves an empty file (tried) | Extracted as `.mks` with `-f matroska`. PGS stays `.sup` | Bug |
| **D20** | A converted track keeps words of the old one: "DTS-HD MA 7.1" becomes "7.1 EAC3 7.1", "TrueHD Atmos" becomes "TrueHD Atmos EAC3 7.1", although it is made 5.1 | Words for the old codec and channels go, and more than two channels are named 5.1: "EAC3 5.1" | Wrong label in the film |
| **D21** | Every converted track is made 5.1; a stereo one gets four silent channels | Mono and stereo stay as they are, everything else becomes 5.1 | The owner asked for it on 2026-12-27; a receiver can then still make surround of stereo |
| **D22** | CLI: ffmpeg asks on the console whether to overwrite an output that exists | It is left alone: "❌ Output already exists: …", exit 1. D18 holds for the command line too | The window never overwrites either; without an answer ffmpeg would keep the file and still end well |
| **D23** | Every new track gets 640k, also mono and stereo | 128k, 256k and 640k for 1, 2 and 6 channels | F12 |
| **D24** | A file whose tracks are numbered otherwise than in the first is skipped: "Selected … track differs from the preview" | The track is looked for by its language; not found: "No track like the chosen one (eng)" | F8 |
| **D25** | `-map 0:v` takes a cover picture along, and Matroska then holds it as a second film track; the fonts of ASS subtitles are lost | Covers are left out, fonts are kept | F14 |

The owner said on 2026-12-27: what the original can do is what matters; how it does it may be improved. D18 is T7's; D19 and D20
are T13 (`media`, with `wanted` values in the golden data), after T12.
Apart from D18, never delete a user's file.

---

## 4. Facts already proven

**Tools**

| What | Where |
| --- | --- |
| Blood 0.0.21 | `blood` on PATH; guides: `blood guide list`; signatures: `%LOCALAPPDATA%\blood\v0.0.21\share\blood\skill\{SKILL.md,std.sig,pkg.sig,references\}` |
| Python 3.14 with tkinter | `C:\Users\Stefan\AppData\Local\Python\pythoncore-3.14-64\python.exe`. Plain `python` in Git Bash is the Store stub |
| ffmpeg (2024-02-22), ffprobe 6.1.1 | `E:\DoVi Scripts\tools\` |
| GPU | RTX 3090; `hevc_nvenc`, `overlay_cuda`, `subtitles` present |
| Phial (Vial), a working Blood app | `C:\Users\Stefan\Documents\repos\vial`. **Read only.** The owner allows reuse of its theme and components. MIT: keep its copyright notice with copied code |

**Blood and its toolkit**

1. `ui` and `ui.app` build and run on Windows with the manifest in `spec/contract/app/package.blood`. `ui.desktop` does
   **not** build here (inline assembly). Do not use it; write the Win32 calls, as Phial's `win/shell.blood` does.
2. `Runner.open_headless` with `WindowHost.screenshot` writes a true PNG in about a second and opens no window:
   `spec/probes/headless`. Use `ui.FACE_MONO` for paths, times and the console. It is
   drawn in Cascadia Mono; `r.font(ui.FACE_MONO, "Consolas")` before the window opens did not change that, and it is fine.
3. All symbols the original uses are drawn, in one colour.
4. `std.sys.spawn_io` streams stderr while ffmpeg runs: `spec/probes/spawn`. `IoChild` is linear: end it with `wait` or
   `abort` on every path. `read_stderr_within` has a timeout, which is where to look for a cancel. `abort` kills the
   process tree.
5. A child started that way gets a console without a window, also from a program that has no console. No
   `CreateProcessW` of our own is needed.
6. One exe for both uses works: a console program whose manifest has `consoleAllocationPolicy` = `detached`
   (Windows 11 24H2 and later). From a shell it has the shell's console; started by a program without a console it has
   none, and none flashes: `spec/probes/console`. On older Windows, call `FreeConsole` when the program is the only one in
   its console (`GetConsoleProcessList` = 1) and has no arguments.
7. The toolkit has no file drop and moves 24 pt per wheel notch. Phial puts a window procedure in front of the toolkit's
   (`library/mouse.blood`); `WM_DROPFILES` goes the same way.
8. A window holds 256 nodes unless `WindowSpec.capacity` says more. Set 4096.
9. Package names may not be Windows device names (`con`, `aux`, …).
10. While the window is moved, resized or its menu is open, Windows runs a loop of its own, and the toolkit draws nothing
    until that ends. Progress and log would stand still (R9). Phial hands such messages to Windows between two turns of its
    loop and draws from a timer meanwhile: `library/drag.blood`.
11. The toolkit also calls `draw` only to look what is under the pointer, and passes over most of it. What `draw` notes
    (sizes, what is on show) counts only from a whole call: `Seen.free` in Phial.
12. Phial encodes with Media Foundation, not ffmpeg, and starts no child processes: nothing to take over for T2, T4 or T10.
    Its trim timeline (`library/view.blood`, `timeline`), long list (`library/grid.blood`) and jobs with progress and cancel
    (`library/worker.blood`) do match ours.

**The original**

13. Its window logic runs without a window: `spec/harness.py` calls `_result_summary`, `_prepare_jobs` and `_run_audio` on
    a stand-in object and prints what they say.
14. `py:116` and `py:165` decode with cp1252 here. That is D4.

**Burning, run with the original's own commands on 2 s samples**

| Input | Result with this ffmpeg |
| --- | --- |
| HDR10, 10 bit, without mastering data on the stream, text subtitle | Works |
| HDR10 **with** mastering data | Fails: `hevc_metadata` has no option `master_display` (nor `max_cll`) |
| 8-bit video | Fails: `hwdownload,format=p010` cannot take 8-bit frames |
| Image subtitle | Fails: `overlay_cuda` was given an overlay in normal memory. Tried with a generated picture, not yet with real PGS |
| `'` in the path | Fails: `\'` does not work inside quotes in a filter |
| HDR10 that works | Keeps the PQ transfer but **loses** mastering and light level data, although the window says it is preserved |

These worked: CPU `overlay=format=yuv420p10` then `format=p010` into `hevc_nvenc`; and for 8 bit
`hwdownload,format=nv12,subtitles=…,hwupload_cuda`.

---

## 5. Interfaces between the tasks

**Types** are in `spec/contract` and compile. T1 copies them into place. After that they change only through the
orchestrator, since several tasks build on them at once.

**Functions.** Names and meaning are fixed; `mut`, `move`, `view` and `needs` are the implementer's.

```
// media/text.blood
format_duration(seconds: Option<str>) -> str      // "N/A", "1:02:05", "1 day, 0:00:00"
format_seconds(seconds: f64) -> str               // the same for a number
parse_time(text: str) -> Option<f64>              // H:M:S, M:S, S
hms(seconds: f64) -> str                          // "01:02:05"
human_size(bytes: Option<str>) -> str
size_line(before: u64, after: u64) -> Option<str>
ffmpeg_time(line: str) -> Option<f64>
codec_label(codec: Option<str>) -> str
file_name(path: str) -> str
beside(path: str, suffix: str) -> str             // folder + stem + suffix
// media/probe.blood
parse_probe(json: str) -> Probe                   // fails BadProbe
of_kind(p: Probe, kind: str) -> Vec<Stream>
title_of, layout_of (Stream) -> str
is_convertible, is_ass, is_text_sub, is_image_sub, has_dovi (Stream) -> bool
seconds_of(p: Probe) -> Option<f64>
same_track(first: [Stream], here: [Stream], track: Option<u64>) -> bool
// media/plan.blood
plan_audio(audio: [Stream], choice: AudioChoice) -> Vec<AudioPlan>
plan_subs(subs: [Stream], action: SubAction, track: Option<u64>) -> Vec<SubPlan>
// media/command.blood: each returns the whole argument list, `ffmpeg` first
audio_command(ffmpeg, path, out, plan, has_subs)      both_command(ffmpeg, path, out, plan, subs: Option<[SubPlan]>)
subs_command(ffmpeg, path, out, plan)                 no_subs_command(ffmpeg, path, out)
extract_commands(ffmpeg, path, subs) -> Vec<Extract { args, out }>
crop_command(ffmpeg, path, out, start, end, streams)
as_logged(args) -> str                                as_copied(args) -> str     // D5
// media/burn.blood
cq_of(text: str) -> u32                               // clamped to 0-51; 15 when it is no whole number
burn_command(ffmpeg, path, out, track, sub: Stream, video: Stream, cq)
both_burn_command(ffmpeg, path, out, plan, track, sub, video, cq)
// media/mastering.blood
frame_data(json: str) -> Vec<SideData>                // from ffprobe -show_frames; fails BadProbe
mastering_command(mkvpropedit, out, data: [SideData]) -> Option<Vec<str>>       // None: nothing to write
// media/outputs.blood, jobs.blood, summary.blood; `exists: |str| -> bool` is passed in
outputs(path, options, subs) -> Vec<str>
check_job(path, probe, first: Probe, options, exists) -> Job
result_lines(path: Option<str>, probe: Option<Probe>, options, exists) -> Vec<str>
// media/argv.blood
parse_args(args: [str]) -> Cli                        // Window, Audio, Crop, Help, Wrong { text }
// win
pick_files(owner: u64, title: str, kinds: [(str, str)], many: bool) -> Vec<str>
copy_text(text: str) -> bool
watch_window(hwnd: u64)                               take_dropped(hwnd: u64) -> Vec<str>
start_console() -> Option<CodePages>                  end_console(before)            // also after an error or Ctrl+C
leave_console()                                       set_title_colour(hwnd: u64, colour: u32)
// app/config.blood, run.blood, work.blood
load_config(path) -> Config                           save_config(path, Config)
run_command(args, total: Option<f64>, job, on_line, on_pct, is_cancelled, parse_time) -> Outcome
                                                      // Done, Failed { code }, Cancelled, NotStarted { why }
probe_file(ffprobe, path, is_cancelled) -> str        // the JSON; fails ProbeError { why }, also when cancelled
work(desk)                                            // the task; Desk.add(Ask), Desk.take() -> Vec<Event>, Desk.kill()
                                                      // kill ends every Ask added before it, and none added after it
// app/mastering.blood
keep_mastering(config, program_files, path, out, video: Stream, image: bool) -> Option<str>    // after a burn; Some is a line for the log
// app/enabled.blood: what can be pressed, and what the buttons say; for the state and the view
running, can_browse, can_process, can_cancel, can_copy, can_copy_log (s) -> bool
process_label, copy_label, progress_label (s) -> str
// app/state.blood, view.blood
State.on(mut s, msg) -> Vec<Effect>  needs { std.sys.Fs }
State.wait_to_tell(mut s, now_ns)                     // tips
draw(s: State, mut v: ui.View<Msg>)
```

**Division of labour in `app`:** `State.on` is the only thing that changes `State`. The view reads it and sends `Msg`.
`main` carries out each `Effect`. The worker knows neither.

**Keys for tests.** Tests and screenshots find controls by these: `header`, `browse`, `details`, `settings`, `queue`,
`tab-audio`, `tab-crop`, `tab-subtitle`, `tab-combined`, `page`, `result`, `dry`, `console`, `copy`, `process`, `cancel`, `progress`,
`log`, `status`, `modal`; choices are `<group>-<number>`, for example `audio-3`, `both-sub-burn-0`.

---

## 6. Rules for every subagent

1. Read `SPEC.md`, your task, and the `py:` lines it names, before writing. Then `blood guide language` and
   `references/traps.md`.
2. Change only the files your task owns. Something wrong elsewhere, or a contract that does not fit, goes in your report.
3. Test first where there is golden data. Break the code once to see that a new test notices.
4. Before handing back: `blood check --all-errors`, `blood lint`, `blood test` for the packages you touched. One `blood` command
   at a time per checkout; work in a worktree of your own.
5. Keep commands short. A check script ends within about a minute. Start independent slow checks at the same time in
   one call, but do not overload the computer: at most two ffmpeg runs, one encode on the GPU. Run every test you
   normally would; do not skip slow ones.
6. The owner may be using this computer. Do not open a window, move the pointer, take the focus or change the
   clipboard. Use headless tests and screenshots. Only T11 uses the screen, after the owner said it is free.
7. Samples come from `tools/samples.py` and go in a temporary folder. Never read or write the owner's videos, their
   `.mkvtoolkit_config.json`, or anything in `vial`.
8. Do not delete files you did not make. Do not push or publish anything.
9. Comments say why, not what, in the plain style of Phial's code.
10. Report: what is done; each acceptance item with the command that shows it and its result; what differs from the
    original; what is not finished. If a test fails, say so and show it.

---

## 7. Tasks

### T1. Foundation

- **Needs** nothing. **Owns** `workspace.blood`, all `package.blood` and the lock, `media/types.blood`, `app/types*.blood`,
  `tools/golden.py`, `tools/samples.py`, `tools/check.sh`, `media/golden_data_tests.blood`, `AGENTS.md`, `LICENSE-THIRD-PARTY.md`.
1. Copy `spec/contract` into place, add `win` with an empty `api.blood`, and a `main` that returns 0. Everything checks and
   builds. Commit this first: the worktrees start from it.
2. `tools/golden.py`, from `spec/harness.py`: runs the original and writes `media/golden_data_tests.blood`, the cases as JSON
   in string constants. Fixtures: at least 25 probes that cover every branch in M1-M8 (no tags; empty language; spaces
   around titles; quotes, `$`, `«»` and Japanese; 1, 2, 3, 6, 8 channels; DTS, TrueHD, FLAC, Opus; ASS, SSA, SRT, WebVTT,
   mov_text, PGS, DVB, DVD, unknown; attachments; no audio, no video, no subtitles; HDR10 with fractions, numbers,
   missing and broken values, a zero denominator; HLG; Dolby Vision; missing and odd durations; Windows paths with
   spaces, `'`, `[`, `,`, `;`).
3. Groups: `text`, `plan`, `command`, `burn`, `outputs`, `jobs`, `summary`, `transcript` (all four `_run_*`, dry and not, with
   failures, skips and cancel; `run_ffmpeg` is the original's, only `subprocess.Popen` and `Path.exists` are
   replaced), `argv`. Cases touched by section 3 are marked
   with their D id and hold both the old and the wanted result.
4. `tools/samples.py <folder>`: makes 2-5 s files with ffmpeg: DTS + AC-3, TrueHD 5.1 (its encoder stops there), FLAC 7.1 + Opus, ASS + SRT, HDR10 10 bit with
   mastering data in the container (written by `tools\mkvtoolnix\mkvmerge.exe`), 8-bit SDR, no audio, names with spaces, accents and `'`, and a real PGS stream (written
   byte by byte, ffmpeg cannot encode it).
- **Accept when** golden data is made twice with the same result; every function of M1-M8 appears in it; ffprobe reads each
  sample with the expected streams; `blood test` passes.

### T2. Plans and commands (`media`, part 1)

- **Needs** T1. **Owns** `media/{text,probe,plan,command,burn,outputs}.blood` and their tests.
1. M1-M6 with the signatures in 5. Rounding is the original's: `round` is half to even (`std.f64.round_ties_even`), `:.1f` and
   `:.0f` round the exact binary value.
2. `parse_probe` takes missing and unknown fields calmly and keeps side data values as text.
3. D3 (`size_line`), D5 (`as_copied`), D11, D13. Quoting follows the rules `CommandLineToArgvW` undoes.
- **Accept when** all cases of `text`, `plan`, `command`, `burn`, `outputs` pass, and `as_copied`, split by `CommandLineToArgvW`
  (checked from Python), gives the arguments back for every command.

### T3. Windows (`win`)

- **Needs** T1. **Owns** `win/`.
1. Take what is needed from Phial's `api`, `com`, `sdk`, `shell`, `mouse`; leave out the rest.
2. `pick_files`: several files, several filters, title, owner window; empty when dismissed. The apartment is
   `CoInitializeEx(0, 2)`.
3. `watch_window`: window procedure in front of the toolkit's. `WM_DROPFILES` (after `DragAcceptFiles`) collects all paths, also
   longer than 260 characters, and wakes the window; the wheel moves four times as far. `take_dropped` empties the
   collection.
4. Console: `start_console` sets UTF-8 for output and input when there is one, `end_console` puts the old code pages back,
   `leave_console` is fact 6 for older Windows.
5. Title bar in the colour of the page (Phial's `set_title_colour`).
- **Accept when** tests cover text conversion, filter building, and a drop: a hidden test window of the test's own is sent
  `WM_DROPFILES` with a `DROPFILES` block holding three paths, one with Japanese. The dialog itself is tried by T11; say so.

### T4. Running ffmpeg (`app/run.blood`)

- **Needs** T1. **Owns** `app/run.blood`, `app/config.blood` and their tests.
1. `run_command`: `spawn_io`, stdin and stdout null, stderr captured. Bytes to lines at `\n`, `\r` and `\r\n`, also when a line or a
   character is cut by the read; UTF-8 with replacement; blank lines dropped; the last line without an end counts.
2. Percentage from `media.ffmpeg_time`, at most 100, and 100 at the end.
3. Cancel is noticed within 150 ms, kills the tree and gives `Cancelled`, never `Failed`.
4. `probe_file(ffprobe, path, is_cancelled)`: stdout whole, UTF-8; Cancel ends it like a command (D6); on a bad exit the message holds ffprobe's stderr.
5. Config: C1-C3.
- **Accept when** tests pass for lines cut at every place, a success, a failure, a program that is missing, a cancel after
  300 ms of a long run (no ffmpeg left, checked by pid), and a config round trip read by the original's `_load_config`.
- `media.ffmpeg_time` comes from T2. Until it is merged, pass the function in from the test.

### T5. Parts (`app/skin.blood` and controls)

- **Needs** T1. **Owns** `app/{skin,tips,parts,timeline}.blood` and their tests, `tools/shots.py`.
1. From Phial's `library/skin.blood`, for one theme (Astral), without `Skin`, textures, mist or `clip`: `rgb`, `look`, `key_glass`, `groove`,
   `sheet`, `edge`, `button`, `radio_row`, `typing`, `question`, `chips`. Follow Phial's `DESIGN.md`: no idle motion, no wide glow, nothing
   shifts. The filled button is the gradient `#4c7dff` to `#163894`.
2. New: `check_row`, `tab_bar`, `card` with a titled frame, `flag`, `progress` (blue, green, red), `table` (header, rows, colour per
   row, picked row), `console` (list that draws only what is on show, wraps, stays at the end unless scrolled up), `scroll_page`.
3. Colours for meaning, each at least 4.5:1 on its ground: video `#8fb4ff`, audio `#7ed6a5`, subtitle `#f0cd86`, good `#7ed6a5`, warning
   `#e8bd6c`, bad `#ff8078`, text `#eef3fc`, muted `#9eb0cf`.
4. Tips from Phial's `tips.blood`: after 450 ms, gone at a press, always inside the window, several lines when long.
5. Timeline (W8): geometry and dragging as pure functions, drawn with canvas and rects. Constants `py:1017-1022`, ticks
   `py:1155-1179`. Tick labels that would touch are left out.
6. `tools/shots.py`: builds a gallery entry, makes PNGs headless at 1x and 2x.
- **Accept when** headless tests press and tab to every part, the timeline's pure functions agree with Python on 200 random drags,
  contrast is computed in a test, and the gallery pictures were looked at and are in the report.

### T6. Jobs, summary, arguments (`media`, part 2)

- **Needs** T2. **Owns** `media/{jobs,summary,argv}.blood` and their tests.
1. `check_job` (M7), `result_lines` (M8), `parse_args` (L3).
2. Reasons follow the order of the original's branches, including that a later check overwrites an earlier reason.
3. The help texts are taken from the original's output with the program name `mkvtoolkit`.
- **Accept when** all cases of `jobs`, `summary`, `argv` pass.

### T7. The worker (`app/work.blood`)

- **Needs** T2, T4, T6. **Owns** `app/work.blood` and its tests.
1. `Desk`: mutex with an inbox and an outbox, and an event to wait on. See Phial's `library/worker.blood`. An idle worker uses no
   processor time.
2. `Probe`, `Prepare` (the first file's probe is reused, the others are read; Cancel ends it), `Run`.
3. `Run` is R1-R8: the four `_run_*` methods with their texts, in one loop where they are the same.
4. D3 at the four places of the original.
- **Accept when** the `transcript` cases give the same events in the same order with a stand-in for ffmpeg, and real runs on the
  samples pass for all audio, subtitle and combined actions but burning, for extract and crop: outputs have the
  expected streams by ffprobe, a dry run leaves the folder as it was, and an output that exists is skipped.

### T8. State (`app/state.blood`)

- **Needs** T5 (for the timeline functions), T6. **Owns** `app/state.blood` and its tests.
1. `State.on` for every `Msg`, W1-W17 as behaviour. The summary is worked out again after each message that can change it, and not
   while a run is on.
2. Events that belong to a file no longer loaded are dropped.
3. `ScrollList` and `ScrollLog` go through `table_scroll` and `console_scrolled`. A new list starts at its top; the console follows its end
   again when a run starts.
4. What is enabled is in `app/enabled.blood`, which is there already. A message for something that is off changes nothing.
- **Accept when** tests cover every `Msg` and every row of this table:

| When | Then |
| --- | --- |
| Three files chosen | List of three, first one probed, count "3 files" |
| Process without a file | Alert "No file" |
| All jobs skipped | Alert "No ready files", nothing runs |
| Review dismissed | Nothing runs, reasons stay in the list |
| Options changed while running | The run keeps its own |
| Dry run ends | "✅  Done!" for 2 s, console open, Copy enabled |
| One job fails | Status starts "Error: ", console opens |
| Cancel with two jobs waiting | Cancelled, "Not run" twice, status "Cancelled · …" |
| Tab changed after a run | Jobs cleared; "Not in crop" from the second file on in Crop |
| Start typed as `1:00` | Handle at 60 s, text left as typed |
| Handle dragged | Text becomes `HH:MM:SS` |

### T9. The view (`app/{view,pages,modals}.blood`)

- **Needs** T5; can start together with T8, since both build on `app/types.blood`. **Owns** those files and
  `app/drawn_tests.blood`.
1. W1-W16, W18, W19. Texts from the original, symbols included; D7 replaces the drag and drop texts.
2. Between 700 x 650 and full screen nothing is cut off or overlaps; long names end in "…" and have a tip. The page of
   the tab takes the space that is left, and scrolls.
3. Panels keep the focus inside, and Escape closes them. `question` takes its width: the review is as wide as the original's (820), but never
   wider than the window less 48.
- **Accept when** headless tests press every control and see its `Msg`; and pictures were looked at for: empty, one file, three
  files, each tab with each picker open, burn settings, running, failed with console, settings, review, alert; at
  700 x 650, 820 x 780 and 1600 x 1000, with long names and Japanese titles.

### T10. Repair burning

- **Needs** T2 merged; can run beside T7-T9. **Owns** `media/burn*.blood`, and only the burn texts in `app/pages.blood` after T9.
1. Make every failing row of the table in 4 work. Choose the filter chain from the video's bit depth and transfer and the
   kind of subtitle (`Stream.pix_fmt` is there for this). Stay on the GPU where a tested chain allows it. Keep `hevc_nvenc`, `-cq`, `-preset p7` and the AQ options.
2. Do not force bt2020 matrices onto SDR video.
3. HDR10 mastering and light level data: find out whether this ffmpeg can carry them with NVENC. If yes, do it. If not,
   change the text so that it promises only what is true, and say in the report what would be needed.
4. The two combined and subtitle builders share one chain.
5. Found out: ffmpeg hands on the colour tags always, but mastering and light level data only when they are in the MKV header
   *and* the subtitle is text. T12 puts them back in the other cases. T9 therefore writes, in both tabs, the note as in
   the original ("ℹ  HDR10 metadata preserved.  Dolby Vision RPU cannot be preserved during re-encode.") and in the tip of
   "burn" "HDR10 metadata is preserved (some files need MKVToolNix for it);" in place of "HDR10 metadata is preserved;".
- **Accept when** for HDR10 with and without mastering data, HLG, 8-bit SDR, text and PGS, and a path with `' [ ] , ;` and an accent:
  ffmpeg ends with 0, a frame shows the subtitle (looked at), transfer and primaries are as in the source, and video
  outside the subtitle differs from the source no more than an encode without it does. The report has a table old
  against new.

### T12. Mastering data after burning (`media/mastering.blood`, `app/mastering.blood`)

- **Needs** T4, T10. **Owns** those two files and their tests. The orchestrator puts the call into `app/work.blood` after T7.
1. Tried by hand and works: `mkvpropedit <out> --edit track:v1 --set <name>=<value> …` writes the data into the header in place,
   0.5 s for 400 MB. Names: `chromaticity-coordinates-{red,green,blue}-{x,y}`, `white-coordinates-{x,y}`, `max-luminance`,
   `min-luminance`, `max-content-light`, `max-frame-light`. Values are plain decimals; it refuses `9.99e-05`. Exit 0 is good, 1 is
   good with warnings, 2 is an error and leaves the file as it was.
2. Where the data comes from: `Stream.side_data`; for a source that has it only inside the video, the first frame, 0.04 s:
   `ffprobe -v error -print_format json -select_streams v:0 -show_frames -read_intervals %+#1 <path>`, `frames[0].side_data_list`.
3. Only for a PQ source (`smpte2084`) that has such data, and only when ffmpeg did not hand it on (5 in T10): otherwise
   nothing is started and nothing is needed. Mastering and light level data are independent; either may be missing.
4. `mkvpropedit.exe` is looked for beside ffmpeg, in `mkvtoolnix\` beside ffmpeg, then in `%ProgramFiles%\MKVToolNix\`.
5. The burn is a success whatever happens here. When the data could not be written, one line in the log says so and why. When it
   was, nothing is said, so the golden transcripts stay as they are. A running mkvpropedit is not killed by Cancel, since it
   writes into the finished film; a dry run does none of this.
- **Accept when** real burns give an output whose mastering and light level data equal the source's to 6 digits: PGS with
  the data in the header; PGS and text with the data only inside the video; and text with the data in the header without
  starting mkvpropedit. HLG, SDR and PQ without the data start nothing. The output decodes without a message.

### T11. Put together, and audit

Two agents, one after the other. The second must not have written any of the code.

**T11a. Together.** Needs T3, T7, T8, T9. Owns `app/main.blood`, `app/cli.blood`, `tools/finish.py`, `README.md`.
1. `main`: arguments decide between window and command line. The loop is Phial's (`library/main.blood`): messages are collected in
   `r.next` and handled after it, then effects, then events of the worker; 33 ms between looks while busy, long waits
   while idle. The worker is a forked task. Closing kills ffmpeg (D15). Progress goes on while the window is dragged (fact 10).
2. `cli`: L1-L5, D12.
3. `tools/finish.py`: from Phial's, but the program stays a console program; manifest of fact 6 with PerMonitorV2; version; an icon
   made for this app, not Phial's.
4. `tools/check.sh`: check, lint, all tests, release build, finish, `--help`.
- **Accept when** the command line's stdout in dry runs equals the original's (D4 aside), exit codes are right, a real `crop` and `audio` make
  good files, and an idle window uses no processor time over 10 s.

**T11b. Audit.** Needs all, T12 to T21 included. Changes nothing, reports findings.
1. Go through section 2 id by id: met or not, with the evidence. Compare every text in quotes in the original from `py:912` on
   with the port, by script, and explain each one missing.
2. Run all actions on all samples with both programs and compare the streams, tags and dispositions of the outputs by script.
   Burning is compared with T10's report instead.
3. On the screen, **after the owner said the computer is free**: file dialog, drop from Explorer, clipboard, 100 % and 150 % scale,
   dragging the timeline, cancelling, closing during a run, starting from Explorer without a console.
- **Accept when** every id has a verdict. Findings go back to the task that owns the file.

### T13. Repairs in `media`

- **Needs** T12. **Owns** `media/{command,plan}.blood`, their tests, `tools/golden.py` and the golden data. D19 and D20, with `d` and `wanted`
  in every golden group they touch, made by the original with only that departure changed.
- **Accept when** all tests pass, and a DVD, a DVB and a PGS subtitle are really extracted and read back by ffprobe.

### The new features in detail

**F2. Speed and time left.** ffmpeg's lines carry `speed=3.4x`.
1. The progress reads `i/n · pct % · 12 min left · 3.4×`. Time left is (length - done) / speed, smoothed, so that it does not jump; "less than a minute
   left" at the end. Nothing is said in the first 3 s, for `speed=N/A`, or without a length. It speaks of the file at work, not of the queue.

**F1. The crop's start.** With `-c copy` a cut starts at the keyframe before the wanted time: 7 s to 12 s gave 12 s of film where
keyframes were 10 s apart. Tried: `ffprobe -v error -select_streams v:0 -show_entries packet=pts_time,flags -read_intervals <t>%+#1 -of csv=p=0`
names that keyframe in 0.05 s, also in the middle of 480 MB.
1. Two choices: "Fast, starts at a keyframe" (as now) and "Exact, encodes the video again".
2. Fast: under the times "Really starts at 00:00:05.4, 1.6 s earlier", and a button that moves the start there. The timeline marks
   the place. It is looked up by the worker a moment after the last change, and an answer for an older time is dropped.
3. Exact: `hevc_nvenc` with the pixel format, colour tags and options that burning uses (one place for both), a CQ field, all else copied, also
   a cover picture (`-c:v` would encode that too, and fail); mastering data by T12; the Dolby Vision warning. Tried: 7 s to 12 s gives 5.000 s. The RESULT text says "Video: re-encode HEVC (NVENC)".
4. No video chosen: the choice is off and nothing is looked up.
Later change: `spec/improvements.md` N12 (the cut strip's one row until it is opened, and the quality field).
- **Accept when** real cuts of both kinds, also of 10 bit HDR10, start where the window said, to one frame.

**F3. Preview of a burn.** Tried, 0.2 to 0.5 s:
- text: `-ss <t> -copyts -i … -vf <chain of the burn> -map 0:V:0 -frames:v 1`. Without `-copyts` the subtitle is missing.
- image: reading has to begin *before* the subtitle appears, with `select='gte(t,<t>)'` at the end of the chain; from the time itself it is missing.
1. "Preview" beside the burn's track picker, on both tabs, once a track is chosen. It shows the frame in a panel with "Earlier" and "Later", which go
   to the subtitle before and after; the first is the next one after a tenth of the film. Times come from ffprobe's packets of that track; empty
   PGS packets are the ends, not subtitles. Only the part of the film around the place is read (`-read_intervals`): ffprobe reads every byte of what it passes over,
   which is minutes for a whole film of 50 GB. "Earlier" and "Later" are only off once nothing was found on that side.
2. The chain is the burn's own, from `media/burn.blood`, not a copy. HDR is mapped to SDR for the screen, and a line says so.
3. By the worker, cancelled by closing the panel. The picture is a temporary file, deleted afterwards. Nothing is written beside the film.
- **Accept when** pictures of a text and a PGS track, SDR and HDR10, show the subtitle, and equal the same frame of a real burn but for the encoder's loss.

**F4. Output folder, and existing outputs.**
1. In Settings: "Beside the source" (as now) or a folder; "Skip" (as now) or "Add a number": `Film.fixed (2).mkv`, the first that is free.
   **Overwriting is not offered.**
2. Two files of one run may want the same name in one folder. The second then counts as existing. That is seen when the jobs are prepared.
3. RESULT and log show the real path; the list and the review show the name, with the path in the tip, because a column cuts the name off a path. A folder that is missing or not writable skips the job with a reason.
4. `media.outputs` stays pure: folder and `exists` are passed in. The check right before a start stays; with numbers, the next free one is taken.
   D18 holds for the name that was really used.
- **Accept when** real runs cover both choices, two sources with one name, Extract with several outputs, and a folder that vanished.

**F5. Remembering.**
1. Config gains a key `window` (tab, actions, CQ, crop kind, details and console open, size and place). `ffmpeg` and `ffprobe` stay where they are, so the original
   still reads the file; its own Save drops our key, which costs only the memory.
2. Never remembered: files, tracks, times, Dry Run. A value that makes no sense falls back alone, as in C2.
3. Written on closing and after Save. A place that lies on no screen any more is not used.
- **Accept when** a round trip, damaged values and a file from the original are tested.

**F6. Installer and updates.** Phial has all of it and is the pattern: `tools/pack.sh`, `library/update.blood`,
`win/http.blood`, `recorder/main.blood:18` and `.agents/skills/phial-release/SKILL.md`. The packages come from the GitHub releases of `stefvvn/mkvtoolkit`, which is public.
1. `tools/pack.sh VERSION FOLDER` builds, finishes and packs with `vpk` (Velopack): `MKVToolkit-Setup.exe`, `MKVToolkit-<version>-full.nupkg`,
   `releases.win.json`. Unsigned, like Phial. `vcruntime140.dll` goes in, since a fresh Windows lacks it. Per user, without administrator rights; a
   start menu entry; no portable package, but a plain exe goes on working from any folder.
2. The program is started by the installer with `--veloapp-…`. Those end at once with 0, before the arguments are read.
3. **Settings survive an update.** Velopack replaces the program's folder, so an installed copy keeps them in `%APPDATA%\MKV Toolkit\`. C1 stays
   for a copy that was not installed. The first start of an installed copy asks for nothing.
4. Settings shows the version. At the start, at most once a day, and on "Check for updates" the worker reads the list of releases. A newer one is
   offered as "Update to 0.1.7"; nothing is downloaded before the click. Then: percent, size and SHA-256 checked, `Update.exe` takes over and
   starts the app again. Without a network nothing is said, unless the user asked.
5. Never during a run: the button is off then, with a tip that says why.
6. A copy that was not installed says so and links to the releases page instead.
7. On another computer the default programs (`py:37-38`) do not exist. If there is no config and they are missing, `ffmpeg.exe` and `ffprobe.exe` are looked for on the
   `PATH`. If that fails too, the status says so and Settings opens with the first Browse. ffmpeg is not packed: it would be 200 MB, and its licence asks for more.
8. An uninstall removes the program and its settings folder, and nothing else.
Later changes: `spec/improvements.md` N2, N3, N4, N9 and N17 (awake, closing question, logs, replacing the original, reading four at a time and the probe cache).
- **Accept when** the feed, versions and names are tested without a network (a newer, an older, an equal version, a damaged list, a file with
  another hash, a name with `..`), and an install, an update from one version to the next with settings kept, and an uninstall
  were done for real, by the orchestrator with the owner's word, since they change this computer. Publishing a release is the owner's decision.

**F7. Make it play on my TV.** `Options.tv` holds the formats the TV plays, by ffprobe's names, as `media.TvFormats`.
1. Settings lists them with check boxes. Video: H.264, HEVC, AV1, VP9, MPEG-2, Dolby Vision. Audio: AAC, AC-3, MP3, DTS, TrueHD, FLAC, Opus, PCM (every
   `pcm_*`), Vorbis; E-AC-3 is always on, since that is what is made. Subtitles: SRT, ASS/SSA (both), PGS, DVD. What is not in the list does not play. At the start
   it is set for the owner: an LG C5 with the Plex client PlxNative (now Płyń, github.com/plyn-tv/plyn, `docs/formats-and-audio.md`, read on 2026-12-27). It plays H.264, HEVC,
   AV1, VP9, Dolby Vision, AAC, AC-3, E-AC-3 and draws every kind of subtitle itself; so all of these are on, and MPEG-2 and all other audio are off. It could decode FLAC and PCM with
   two channels too, but the owner wants FLAC and Opus converted. What it cannot decode the Plex server turns into AC-3 while playing: that is what the app is to
   save. So ForTv replaces such a track instead of adding one beside it.
2. `AudioAction.ForTv`: every audio track that does not play becomes E-AC-3 (D20, D21, F12), all others are copied, in their order. The track that was
   default stays it; if none was, the first is. `SubAction.ForTv`: text subtitles that do not play become SRT, all others are copied.
3. What cannot be repaired without encoding is a warning of the job, not a reason to skip: "PGS subtitles may not play on your TV", "AV1 video will not
   play on your TV". H.264 with 10 bit (`pix_fmt` with "10") never
   plays, whatever is ticked: "10-bit H.264 video will not play on your TV". Dolby Vision off warns only for profile 5 (`dv_profile` in the side data), as the others carry HDR10 or SDR too.
4. A file in which nothing would be converted and nothing else is asked for is skipped: "Already plays on your TV". With warnings only, "Nothing here can be converted for your TV".
5. With both actions ForTv the output is `<name>.tv.mkv`. RESULT names what is converted and what stays.
6. Convert starts with both actions on ForTv. The details card marks each track that does not play.
Later changes: `spec/improvements.md` N5 to N8, N10, N11, N15 and N16 (twins, stereo formats, picture to HEVC, track rules, 1024 kbps, lost height sound, clearer words, wide Workbench).

**F8. Tracks by language.** The choice is made on the first file. In another file the track is `media.find_track(first, here, track)`:
1. The same number, when `same_track` holds. Else among the tracks of the same language the best by: the same title; the same codec; as many channels; at last the first of
   them. Commentary (`commentary`, `comment` in the title) is never taken for a full track nor the other way round; forced and "signs" subtitles likewise.
2. A track without a language ("und") is only found under 1's first sentence. Not found: skipped with "No track like the chosen one (eng)".
3. `check_job` puts the number found into `Job.audio_track` and `Job.sub_track`; the run uses those. The list shows "track 3" when it is another than chosen.

**F9. Several files and folders.** Browse, drop and "Add" give any number of paths to the worker (`Ask.Gather`), which opens folders (with their
folders, sorted by name as Explorer does, numbers by value), keeps `.mkv .mp4 .avi .ts`, leaves out doubles and the app's own outputs of a file that is also there, and answers once.
At most 2000 files; more is said. Nothing usable: the status says so and nothing changes. New files are added to the list; those that are Completed leave it then.
Later changes: `spec/improvements.md` N13, N14, N15 and N17 (folding and search, Undo my changes, Converted, reading four at a time).

**F10. Queue.** The list shows from the first file on. Each row has ✕, "Clear" empties it, "Retry n failed" checks and runs those that failed or were not run.
Not during a run. The progress is on the taskbar button (green, red after a failure, off afterwards). When a run ends while the window is not in front, the button
flashes and a Windows notification says "3 completed, 1 failed"; a click brings the window. After a run, "Open folder" shows the output in Explorer.

**F11. Checked outputs.**
1. Before a start: the free space of the output's drive must be the size of the source, for Crop its share of the time, or the job is skipped with "Not enough free space: 12.0 GB
   needed, 3.1 GB free". Not for Extract. Unknown counts as enough.
2. Afterwards ffprobe reads the output. The number of video, audio and subtitle tracks must be the planned one and the length within 2 s or 1 % of the source's, the larger; for a
   fast crop it may be longer by what F1 found. If not, the job is Failed with "Output is incomplete: 0:43:10 instead of 1:02:05", and **the file is kept**, since the check may be
   wrong. A source without a length is only checked for tracks. The log says "✅ Checked: 1:02:05, 1 video, 2 audio, 1 subtitle".
Later changes: `spec/improvements.md` N1 and N4 (part files and failure reasons).

**F12. Bit rates.** E-AC-3 is made with 128k for one channel, 256k for two, 640k for 5.1. `media.eac3_bitrate(channels)`. A golden case it touches gets D23.
Later changes: `spec/improvements.md` N6 and N10 (stereo formats and 1024 kbps for lossless 5.1 sound).

**F13. Two pages.** Convert has two groups: audio (ForTv, then "Leave as it is" and the seven actions) and subtitles (ForTv, then "Leave as they are" and the six
actions). Crop stays as it is. The tabs of the original live on beneath: `media.settled(options)` says which of them a page amounts to, so that the
builders, checks and texts stay the golden ones.
1. Page Crop: `tab` Crop. Extract: Subtitle, and audio is left. Audio left, subtitles not: Subtitle. Subtitles left, audio not: Audio. Both changed, or one of them
   ForTv: Combined. The choices for the tab are filled from `both_audio` and `both_sub`. Neither changed: `None`; Process is off and says "Choose something to do".
2. Picking Extract greys out the audio group and says why: "Extracting writes separate files and no film".
3. The two groups stand side by side, so that both are in sight at 700 x 650. The button says "Convert", "Extract subtitles" or "Crop file".
   Settings keeps its buttons and its note below the cards, which scroll.

**F14. Covers and fonts.** Tried: a cover picture is a video stream with `disposition.attached_pic` = 1. Copied by `-map 0:v -c copy` it comes out without that mark, as a second video track of
one frame, which a player may take for the film. `-map 0:V` leaves it out. Attached fonts are not mapped at all, so ASS subtitles are drawn with a wrong font afterwards.
1. `parse_probe` gives such a stream the kind "cover". So nobody counts it as video: not the plans, warnings, burning, the checks of F11 or the choice of the video to look at.
2. Every command that maps `0:v` maps `0:V`. A command that maps subtitles into a film also has `-map 0:t?` and `-c:t copy`; burning and removing do not.
3. Crop offers a cover no more, and its command never gets one.
- **Accept when** a sample with a cover and a font gives, for every action, one video track and, where subtitles stay, the font with its file name; golden cases it touches get D25.

**F15. One bar.** Windows' own title bar is gone, as in Phial (`library/top.blood`, `drag.blood`, `mouse.blood`): the header moves the window and holds, from the left,
the icon and the name, on the right the update button when there is one, a hairline, and the window's keys: minimize, maximize or restore, close, in one piece of cut glass.
1. Dragging, double click, the edges and corners, snapping, the layouts over the maximize key, the window's menu by a right click on the header, Alt+Space and Alt+F4 work as in any window; also maximised, on
   a second screen and at 100, 150 and 200 %. While a panel is open the keys still work, and a press beside the panel closes it instead of moving the window.
2. Pointed at, a key lights and its sign turns gold; only close turns red. Every key has a name for screen readers and a tip.
3. Dragging still lets the progress go on (`win/turn.blood`), and the place is remembered as before (F5).

**F16. What the screen test changed.**
1. A message is heard inside the toolkit's own update (`turn` in `app/main.blood`), so fast typing loses no key. While there is no window yet the loop does not wait: the start takes 0.3 s instead of 2.3 s.
2. Convert and Crop each keep their own scroll place, and a choice that opens settings further down scrolls to them (`Effect.ShowCard`).
3. A panel lies below the bar, with its title and ✕ in one row at its head.
4. For a film that would be skipped RESULT says "Output: none" and "Skipped:" with the reason (`media.skipped_lines`).

**Differences the audit asked about, kept on purpose.** With several files the details card starts closed, so that the list and the choices have the room (W3). Copy Command works as soon as
there is a command, also during a run, and Cancel is off once it was pressed (W12). Action 7 is called "Convert one track, remove other audio": that it becomes E-AC-3 is in the tip (W6).

### Tasks for the new features

They follow the layers, not the features, so that several can work at once. Shared types are in place. Each brings tests; the last four also pictures of their part at
700 x 650 and 820 x 780, and tips in the manner of the original. `app/types.blood` below its line "The window" belongs to whoever has T18 to T21; the rest of
both `types.blood` stays the orchestrator's.

**First wave, side by side.**

**T14. Plans.** F4.4 and F4.1's names, F7 (but 1 and 6), F8, F12, F13.1. Owns `media/{tv,settle,plan,command,burn,outputs,jobs,summary}.blood`, their tests, `tools/golden.py` and the
golden data. `media.outputs` keeps its signature and gives the first names; `media.free_outputs(names, numbered, exists)` numbers them, all outputs of one job with the same number.
Golden cases of the four tabs stay as they are apart from D23. `check_job` and `result_lines` get options that are already settled.
- **Accept when** all golden tests pass, the rules of F7, F8 and F13 have a test each, and commands made from ForTv plans run on real samples and give what was planned by ffprobe.

**T15. Worker.** F2's numbers, F4.2, F4.3 and F4.4 (the check before a start), F8.3 (the run), F9 (gathering), F11. Owns `app/{work,run,gather}.blood`, `media/{pace,verify}.blood`, `win/disk.blood`, their
tests. Until T14 is merged `Job.audio_track` is `None`; then the number of the options counts.
- **Accept when** real runs show each: a pace, a full drive (a stand-in for the function that asks), an output cut short (a stand-in for ffmpeg), a folder of folders, two sources
  with one output name.

**T16. Looking into a file.** F1 without its window part (keyframe, exact cut) and F3 without its window part (times of the subtitles, picture). Owns `media/{exact,preview}.blood`, `app/look.blood`, their tests. The worker already calls `look_keyframe` and
`look_preview`. The exact cut is `media.exact_crop_command`; T20 brings it into the run.
- **Accept when** what F1 and F3 ask for holds on real samples, 8 and 10 bit, text and PGS.

**T17. Windows and updates.** F6 but for its part of the window; for F10 the taskbar and the notification; a folder dialog for F4. Owns `win/{taskbar,notify,http}.blood`, `win/{api,sdk,dialog}.blood`, `app/update.blood`, `tools/pack.sh`,
their tests, and the release section of `README.md`. `app/main.blood` only for F6.2.
- **Accept when** what F6 lists without a network is tested, `pack.sh` makes the three files in a temporary folder, and taskbar and notification calls work on a hidden window of the test's own
  (nothing may appear on the screen).

**T22. Covers and fonts.** F14. Owns `media/{probe,plan,command,burn,verify,exact}.blood`, their tests, `tools/golden.py`, `tools/samples.py` and the golden data. In `app/state.blood` only what F14.3 needs.
- **Accept when** F14's own condition holds.

**Second wave, one after the other**, since they share `app/{state,pages,view,modals,enabled,tips,config,main}.blood`.

**T18. Pages.** F13, F7.1, F7.6, F9's part of the window. **T19. Queue.** F10, F2.1's texts, F4.1's part of Settings, F8.3's and F11's texts. **T20. Crop and preview.** F1 and F3. **T21. Memory
and updates.** F5, F6's part of Settings.

---

## 8. Order, and how to delegate

| Wave | At the same time | Before the next wave |
| --- | --- | --- |
| 1 | T1 | Merged; look over the golden data |
| 2 | T2, T3, T4, T5 | Merged one by one, tests after each |
| 3 | T6 | Merged |
| 4 | T7, T8, T9, T10, T12, T13 | Merged; look at the pictures |
| 5 | T11a | Merged; build runs |
| 6 | T14, T15, T16, T17 | Merged one by one, T14 first |
| 7 | T22 beside T18; T18, then T19, then T20, then T21 | Merged each before the next; look at the pictures |
| 8 | T11b | Fixes, then the audit again for what was not met |

At most four at a time. Each works in a worktree on a branch `t<number>`; the orchestrator merges, and is the only one to
change `types.blood` and this spec.

**Text to give a subagent**

> You do task **T_n_** of `SPEC.md` in your checkout of the `mkvtoolkit` repository. Read `SPEC.md` first (sections 1, 3, 4, 5, 6 and
> your task in 7), then the lines of `reference/mkvtoolkit.py` it names. Change only the files your task owns. You are
> done when every item under "Accept when" holds and you have run what shows it. Do the work yourself, without
> subagents. End with the report described in rule 10. Commit on your branch; do not push.

**The whole is done when** T11b has no open finding, `tools/check.sh` passes from a fresh clone, and the owner has tried the window.
