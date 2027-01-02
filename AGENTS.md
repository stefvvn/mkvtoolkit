# MKV Toolkit in Blood: working notes for agents

`SPEC.md` is the authority for the original's behaviour; `reference/mkvtoolkit.py` is the authority for every text, order and edge case except where the specs depart from it. `spec/redesign.md` describes the new window and wins over `SPEC.md`.

## Layout

`workspace.blood` is the workspace; `package.lock` pins Blood's `ui`, `ui.app` and `image` packages. Tests sit beside their source as `*_tests.blood`; shared test helpers and `pub const`s in one package are visible to its other test files.

```
media/   pure code: no files, no processes, no window
  types.blood       contract types (Stream, Probe, plans, FilmPlan, words, checks)
  text.blood        durations, times, sizes, labels, file names, smart titles
  probe.blood       parse_probe and stream predicates/helpers
  plan.blood        CLI audio plan (M2) and eac3 bit rates
  command.blood     CLI audio and crop commands, as_logged, as_copied
  burn.blood        CQ parsing, burn filter chains, NVENC/HDR flags
  exact.blood       keyframe/time helpers for fast and exact cuts
  film.blood        tv_plan, tidy_plan, plan_like, can_encode, names and checks
  film_command.blood   film_command, stream maps and subtitle outputs
  tv.blood          what the TV plays, twins, warnings, find_track
  languages.blood   language codes and names for the track rules
  failure.blood     failure_reason from ffmpeg's last lines
  words.blood       film_words, film_facts, track names/codecs and picker words
  picture.blood     picture_command (one frame for cards and the film page)
  preview.blood     burn preview packet scan, search state and preview_command
  mastering.blood   frame_data, functions and mastering_command (mkvpropedit)
  outputs.blood     free_outputs, in_folder, numbered names, part_name
  pace.blood        speed and time-left lines from ffmpeg
  verify.blood      Expected, Verdict and verify
  argv.blood        command line parser (parse_args -> Cli)
  package.blood     package manifest
  golden_data_*_tests.blood   generated golden constants (see below)
win/     Win32, COM, dialogs, clipboard, console, drops, disk, HTTP, notifications
  api, com, memory, text16, window, turn, place, clipboard, console, dialog,
  disk, http, process, notify, taskbar, top, package, awake, recycle
app/     window, state, worker, command line
  types.blood       app State/Film/Msg/Effect and config types
  main.blood        entry, window loop and events
  desks.blood, desk.blood   worker routing, queues and cancellation
  pictures.blood    uploaded picture cache
  work.blood        worker loop and request dispatch
  convert.blood, work_live.blood   conversion steps and platform calls
  work_helpers.blood, work_names.blood   reading, probe cache, pictures, output names, free space
  run.blood         run_command and outcome/exit handling
  run_log.blood     run log files and the 30 newest
  probe_cache.blood probe entries under the settings folder
  files.blood       shared path and file helpers
  gather.blood      dropped or picked files and folders, own outputs
  look.blood        looks up keyframes and burn previews without changing the file
  state.blood       State.on and the shared state helpers
  state_films.blood state_films, plans, groups, checks and words
  state_look.blood  what the second worker is asked for
  state_run.blood   run order, stages, taskbar and notification
  state_list.blood  folds and search in the film list
  state_page.blood  cut strip open and picture encode toggles
  state_end.blood   closing, replacing the original, log folder
  enabled.blood     what can be pressed, go key, list and footer words
  film.blood, film_parts.blood   one film's page, tracks table and cut strip
  shelf.blood, workbench.blood   the two layouts
  top.blood, foot.blood, menus.blood, panels.blood, panels_end.blood   bar, footer, menus, sheets
  parts.blood, skin.blood, timeline.blood, tips.blood, focus.blood   controls and drawing
  settings.blood, preview_state.blood, memory.blood, config.blood   settings and remembered values
  update.blood, updates_ui.blood, mastering.blood   updates and HDR metadata after a burn
  cli.blood         command line audio and crop
  view.blood        bar, body, footer, menu, panel, keys and tip together
  drag.blood, fill_data.blood, icon_data.blood, package.blood
  (tests: *_tests.blood, work_convert_tests, work_new_tests, work_real_tests,
   run_through_tests, state_*_tests, controls_tests, film_parts_tests,
   end_tests, run_log_tests, probe_cache_tests)
program/ the program's entry point (`program.main`), which only calls `app.run_program`
gallery/ gallery entry for tools/shots.py: main, shelf_pages, film_pages,
         workbench_pages, chrome_pages, common, preview_png, pages_tests, package
tools/   check.sh, golden.py, samples.py, shots.py, fill.py, icon.py, finish.py, pack.sh, release.py, release_tests.py, finish_tests.py
reference/mkvtoolkit.py   the original, never edited
spec/    contract/, probes/, mockups/, harness.py, redesign.md, improvements.md, ...
docs/    shelf.png, film.png, workbench.png, replace.png (README pictures)
```

Two workers are routed by `Desks` in `app/desks.blood`: the work desk converts, updates and checks; the look desk gathers, reads films, takes pictures/keyframes and makes burn previews, so the window stays live during a run. `Desks.tell` routes an `Ask` by kind, `Kill`/`KillLook` stop the right desk, and the state has at most one look ask in flight.

Naming in `app`: `f` is always a place in `s.films` (`0..s.films.len()`), `id` is always `Film.id`. `film_of(s, id)` turns an id into a place; `order_of(s)` gives places in the order they are shown. Keys such as `film-<id>` use the id; state messages that address a film use a place.

## Rules in brief (SPEC section 6 and redesign)

- Read the specs, your task, and the reference lines it names before writing. The original wins unless a spec explicitly departs.
- Change only files your task owns. A wrong behaviour elsewhere, or a contract that does not fit, goes in the report; do not silently change a contract type.
- Test first where golden data exists; break the code once to see a new test notice.
- Before handing back run `blood check --all-errors`, `blood lint`, `blood test` (one `blood` command at a time in a checkout), and `blood build program.main -o out/mkvtoolkit.exe` when you touch an entry point. `tools/check.sh` runs check, lint, tests, release build, finish and `--help`.
- Keep commands short (about a minute). At most two ffmpeg runs and one GPU encode at a time; do not skip slow tests.
- Do not open a window, move the pointer, take focus or change the clipboard. Use headless tests and `tools/shots.py` for pictures.
- Test files go under `E:\mkvtoolkit-test\` in a folder of your own, 1 GB at most in all, deleted afterwards (`C:` is nearly full).
- Samples come from `tools/samples.py` and live in a temporary folder. Never read or write the owner's videos or their `.mkvtoolkit_config.json`.
- Do not delete files you did not make, do not push or publish.
- Comments say why, not what, in plain style.
- Report: done; each acceptance item with its command and result; differences from the original/spec; unfinished work; any failing test shown.

## Commands and tools

- Python: `C:\Users\Stefan\AppData\Local\Python\pythoncore-3.14-64\python.exe`. Plain `python` in Git Bash is the Microsoft Store stub and fails. `bash` is `C:\Program Files\Git\bin\bash.exe`.
- ffmpeg / ffprobe: `E:\DoVi Scripts\tools\ffmpeg.exe` and `...\ffprobe.exe` (quote the space). Never write there. `mkvmerge` in `E:\DoVi Scripts\tools\mkvtoolnix\mkvmerge.exe` is only used by `tools/samples.py` for the HDR10 mastering sample.
- Blood 0.0.30, pinned by `toolchain` in `workspace.blood` and installed in `%LOCALAPPDATA%\Blood\toolchains\v0.0.30`; the `blood` on PATH is older and switches to it by itself. After a new pin run `blood pkg update`. `blood rewrite` does not run on Windows. `blood guide language|std|testing|packages|effects|traps`, `blood check --all-errors`, `blood lint`, `blood test`, `blood build`.
- One test: `blood test 'film names follow R2 and File extensions' --engine native` (use the test name from a `test "..."` line; a `media.` prefix also works).
- Pictures: `& '...\python.exe' tools/shots.py --out E:/mkvtoolkit-test/<your-folder>` builds `gallery.main`, draws all 176 headless PNGs at 700x650, 820x780, 1600x900 and 1x/2x, and checks their sizes. The folder is created or reused.
- Samples: `& '...\python.exe' tools/samples.py <folder>` makes nine 3-second MKVs and checks them with ffprobe; it exits non-zero on any difference. `05 HDR10 Mastering L'Écran.mkv` needs `mkvmerge`; sample 09 needs a Windows TTF and attaches it as a font.

## Golden data

`tools/golden.py` imports `reference/mkvtoolkit.py` without a window and calls the original on fixed fixtures. Regenerate, never edit generated files by hand:

```
& 'C:\Users\Stefan\AppData\Local\Python\pythoncore-3.14-64\python.exe' tools/golden.py --write
```

The generator is deterministic (clock, cwd, config and hash seed do not affect bytes) and sets the original's `FFMPEG`/`FFPROBE` to the py:37-38 defaults after import.

Generated files (UTF-8, LF, `namespace media`):

| File | Constant | Content |
| --- | --- | --- |
| `media/golden_data_probes_tests.blood` | `GOLDEN_PROBES` | 51 probe fixtures `[{"name":str,"json":str}]` |
| `media/golden_data_text_tests.blood` | `GOLDEN_TEXT` | M1 values (formatting, times, labels, layouts, smart_title, ...) |
| `media/golden_data_plan_tests.blood` | `GOLDEN_PLAN` | CLI audio plans (all seven actions, D11/D20/D21/D23 cases) |
| `media/golden_data_command_tests.blood` | `GOLDEN_COMMAND` | CLI audio and crop commands (D5/D25/D21/D23 cases) |
| `media/golden_data_argv_tests.blood` | `GOLDEN_ARGV` | argument parsing and help texts |
| `media/golden_data_tests.blood` | `GOLDEN_COUNTS` | count test + reading example |

Cases are JSON objects with a unique `name`; `result` is the original's output (`{"error":"TypeName: message"}` when it raises). A case touched by a departure has `"d"` (a string or list) and `"wanted"` with the port's expected value. `GOLDEN_PROBES` entries hold a `json` string for `parse_probe`. Sibling tests read them with `std.json.Cursor`; keep the `std.bytes.of_str` source in a local (`let src`) while the cursor lives (`root.field("x")?`, `.field("name")?.as_str()?`, `next_elem()?`, `opt_field`, `opt_str`). `--coverage` traces `tools/golden.py --coverage` over the groups that remain and prints uncovered lines of the functions they still exercise.

## Blood traps we actually hit

- `let mut` is rejected (`old_syntax`): locals are mutable with plain `let`. This applies to `std.json.Cursor` too.
- `std.json.Bad` cannot be built as `fail std.json.Bad {}` (private fields -> `missing_struct_field`). Use `assert false; return` in an `else` branch of a test (and a `return 0` default in a helper).
- `$` in a string interpolates an identifier: write `$$` for a literal `$` (`"$$HOME"`).
- Values move: a read parameter cannot move a field out (`move` the parameter or `.clone()`), a loop variable is borrowed (`cut.clone()`), and a cloned field must be cloned before its first move. `copy` types (`@derive(Copy)`) are exempt.
- `blood check` compiles `*_tests.blood` too, so an error in a generated test string shows up in `check` as well as `test`.
- A package that others depend on may not open `std.Unsafe` in its `main`: that is why `program` is apart from `app`.
- The toolkit answers wheel, right button and pointer-leave messages itself since 0.0.30. `win/window.blood` and `win/top.blood` stand in front of it, so after an update read what its `shell_win.c` now does with every message they touch; no test sees a click or a notch handled twice.
- `Scroll` and `List` keep `border_w` free at each side: text wrapped by hand for one must be narrower by twice that.
- Test names become identifiers in the namespace: a test named `"a"` collided with `fn a` (`duplicate_definition`). Use descriptive test names.
- Sibling test files in the same package/namespace share `pub const`s; a const file with no test is accepted by `check`/`test`.
- `blood lint` prints advice for fetched packages; `tools/check.sh` filters it to findings on our `media`/`app`/`win`/`gallery` packages and prints a count of the rest, while still failing if `blood lint` fails. Fix warnings (`unused_local`, etc.) in our files; advice is okay.
- PowerShell's console encoding is cp1252 and can display UTF-8 as `?` or replacement characters; files are UTF-8. Use `sys.stdout.reconfigure(encoding="utf-8")` in Python scripts that print emoji/Japanese/arrows, and the full Python path.
- `std.json.Cursor.new` borrows bytes; keep the `std.bytes.of_str` source in a local (`let src`) while the cursor is used (`src.view_of()`).
- Python's original `mkvtoolkit.py` reads `.mkvtoolkit_config.json` beside it at import; `tools/golden.py` sets `o.FFMPEG`/`o.FFPROBE` to the defaults after import and never reads files from the machine.
- `out/mkvtoolkit.exe` and the gallery executable are build outputs; do not commit `out/`. Picture files for the README live in `docs/` and are made with `tools/shots.py`.

## Current behaviour notes

- `media.cq_of` clamps with `max(0, min(51, int(text)))` and returns 15 only when parsing fails (`-1` -> 0, `52` -> 51, `" 7 "` -> 7, `"15.5"`/`""` -> 15).
- A stream without `codec_name` is shown as `?`; it has no File/Burn/ToSrt choice and is copied when kept. Extract is not a separate mode any more: saved subtitles are `File` tracks of the film plan, named `.ass` for ASS/SSA, `.srt` for text, `.sup` for PGS, `.mks` with `-f matroska` for DVD/DVB.
- Films are written under `<final>.mkvtoolkit-part`, checked, then renamed; a failed check keeps the part file and says so in the reason, while cancel and ffmpeg errors delete parts. Failure reasons come from `media.failure_reason`; run logs are in `<settings folder>\logs` (30 newest kept) and probes in `<settings folder>\cache\probes` (5000 entries).
- Gallery page films are built only through `app.State.on` events and messages (`gallery/common.blood` helpers), checked by `gallery/pages_tests.blood`. Scratch files for Converted and Replace live in `_scratch_<group>` beside the shot output while a group runs and are removed at its end. A Convert film fixture must not carry a TV-playable twin (N5), or its badge says Plays and the gallery test fails.
- `fill_data.blood` is generated by `tools/fill.py` from `spec/mockups/fill.png`; `icon_data.blood` by `tools/icon.py`. Do not edit either by hand.
