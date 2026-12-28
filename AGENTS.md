# MKV Toolkit in Blood: working notes for agents

`SPEC.md` is the authority for the port; `reference/mkvtoolkit.py` is the
authority for every text, order and edge case. This file explains the layout,
the golden test data made by T1, and the few Blood traps that cost time.

The new window (tasks T24 to T35) is specified in `spec/redesign.md`, which wins over `SPEC.md`.

## Layout

```
workspace.blood
media/   pure code: types, text, probe, plan, command, burn, outputs, jobs, summary, argv
         (+ *_tests.blood; golden data is in golden_data_*_tests.blood)
win/     Win32, COM, dialogs, clipboard, console: the only foreign functions
app/     types, config, runner, worker, state, view, main, command line
tools/   golden.py, samples.py, check.sh, (later finish.py, shots.py)
reference/mkvtoolkit.py   the original, never edited
spec/    contract/ (starting types and manifests), probes/, harness.py
```

`package.lock` pins Blood's `ui`/`ui.app` packages. The contract types are in
`media/types.blood` and `app/types.blood`; after T1 they change only through the
orchestrator, because several tasks build on them at once.

## Rules in brief (SPEC section 6)

- Read `SPEC.md`, your task and the `py:` lines it names first. The original
  wins wherever this spec does not explicitly depart (section 3).
- Change only the files your task owns. Wrong behaviour elsewhere, or a contract
  that does not fit, goes in your report; do not silently change a contract type.
- Test first where golden data exists. Break the code once to see a new test
  notice.
- Before handing back run `blood check --all-errors`, `blood lint`, and
  `blood test` (for the packages you touched). One `blood` command at a time in a
  checkout. Also run `blood build app.main -o out/mkvtoolkit.exe` when you touch
  an entry point. `tools/check.sh` runs all four steps.
- Keep commands short (a check script about a minute). At most two ffmpeg runs
  and one GPU encode at a time; do not skip slow tests.
- Do not open a window, move the pointer, take focus or change the clipboard.
  Only T11 uses the screen, after the owner says it is free.
- Put test files in a folder of your own under `E:\mkvtoolkit-test\`, 1 GB at most in
  all, and delete them afterwards: `C:` is nearly full.
- Samples come from `tools/samples.py` and live in a temporary folder. Never read
  or write the owner's videos, their `.mkvtoolkit_config.json`, or anything in
  `C:\Users\Stefan\Documents\repos\vial` (read-only reference for layout and
  patterns; never build or write there).
- Do not delete files you did not make, do not push or publish.
- Comments say why, not what, in plain style.
- Report: done; each acceptance item with the command and result; differences
  from the original; unfinished work; any failing test shown.

## Commands and tools

- Python: `C:\Users\Stefan\AppData\Local\Python\pythoncore-3.14-64\python.exe`.
  Plain `python` in Git Bash is the Microsoft Store stub and fails.
- ffmpeg / ffprobe: `E:\DoVi Scripts\tools\ffmpeg.exe` and `...\ffprobe.exe`
  (quote the space). Never write in that folder. `mkvmerge` in
  `E:\DoVi Scripts\tools\mkvtoolnix\mkvmerge.exe` is used only by
  `tools/samples.py` to write HDR10 mastering/light-level data into the MKV
  container; it is required for that sample.
- Blood 0.0.21: `blood guide language|std|testing|packages|effects|traps`,
  `blood check --all-errors`, `blood lint`, `blood test`, `blood build`.
  `blood lint` exits 0 with advice-only findings; that is expected for the
  fetched `ui` packages (see "Decided contract and data notes"). `tools/check.sh`
  filters lint output to findings on our own `media`/`app`/`win` packages and
  prints a count of the rest, while still failing if `blood lint` fails.
- Regenerate golden data (never edit the generated `media/golden_data_*` files by
  hand):
  `& 'C:\Users\Stefan\AppData\Local\Python\pythoncore-3.14-64\python.exe' tools/golden.py --write`
  The generator is deterministic: the clock, cwd, `.mkvtoolkit_config.json`,
  hash seed and existing files on the machine do not affect the bytes. It sets
  the original's `FFMPEG`/`FFPROBE` to the py:37-38 defaults after import.
- Coverage of the original by the golden cases:
  `& 'C:\Users\Stefan\AppData\Local\Python\pythoncore-3.14-64\python.exe' tools/golden.py --coverage`
  runs `sys.settrace` over all group generation and prints every executable line
  of the listed M1–M8 functions, `run_ffmpeg`, `_run_*`, `_finish` and
  `_prepare_jobs` that no case reached.
- Samples:
  `& '...\python.exe' tools/samples.py <temp-folder>`
  makes nine 3-second MKVs, checks them with ffprobe and exits non-zero if any
  stream, channel count, HDR side data, PGS picture, cover or font attachment
  differs.

## Golden data

`tools/golden.py` imports `reference/mkvtoolkit.py` without a window and calls
the original functions for real on fixed fixtures. Nothing in the golden result
is written by hand. The one exception is `wanted` on a case marked with a
`D` id from SPEC section 3; the generator's comments explain how each wanted
value is produced (usually by re-running the original with only that departure
fixed: sizes instead of paths for D3, quoting for D5, `?` for D11, strict time
parsing for D13).

Generated files (all UTF-8, LF, same `namespace media`):

| File | Constant | Content |
| --- | --- | --- |
| `media/golden_data_probes_tests.blood` | `GOLDEN_PROBES` | 51 probe fixtures: `[{"name":str,"json":str}]` |
| `media/golden_data_text_tests.blood` | `GOLDEN_TEXT` | M1 values |
| `media/golden_data_plan_tests.blood` | `GOLDEN_PLAN` | M2/M3 stream plans |
| `media/golden_data_command_tests.blood` | `GOLDEN_COMMAND` | M4 command builders |
| `media/golden_data_burn_tests.blood` | `GOLDEN_BURN` | M5 burn builders and CQ |
| `media/golden_data_outputs_tests.blood` | `GOLDEN_OUTPUTS` | M6 output names |
| `media/golden_data_jobs_tests.blood` | `GOLDEN_JOBS` | M7 job checks |
| `media/golden_data_summary_tests.blood` | `GOLDEN_SUMMARY` | M8 RESULT text |
| `media/golden_data_transcript_tests.blood` | `GOLDEN_TRANSCRIPT` | `_run_*` event traces |
| `media/golden_data_argv_tests.blood` | `GOLDEN_ARGV` | argument parsing |
| `media/golden_data_tests.blood` | `GOLDEN_COUNTS` | count test + reading example |

Sibling `*_tests.blood` files in the same package/namespace can use these
`pub const`s directly (`media.GOLDEN_TEXT` or bare `GOLDEN_TEXT` inside
`namespace media`). The constants are split per group because one string got
large for the compiler; `blood check` and `blood test` compile them in seconds.

### Conventions shared by all groups

- A group constant is a JSON array. Each case is an object with a short unique
  `name` (unique across all groups), plus the fields listed below.
- **No value** is JSON `null`. Some original inputs use `-1` as their own "not
  selected" marker for track indices; those fields (`*_track`, `burn_track`) hold
  the integer `-1`, not `null`. Fields documented as nullable use `null`.
- Booleans are JSON `true`/`false`; counts and indices are integers; times are
  numbers; all paths are full Windows paths with `\` (UTF-8 may include spaces,
  accents, `'`, `[`, `]`, `,`, `;`, Japanese).
- `result` is always the original's output. If the original raises, `result` is
  `{"error":"TypeName: message"}` (for example
  `{"error":"KeyError: 'codec_name'"}`). The error text is Python's deterministic
  `str(e)` on this machine.
- **D cases**: a case touched by a departure has `"d"` set to a string such as
  `"D3"`, or an array `["D1","D5"]` when two departures touch it, plus a
  `"wanted"` field holding the port's expected result. Cases without `d` have no
  `wanted` field. The D ids used in golden data are D1, D3, D5, D11, D13, D19,
  D20, D21, D23, D24, D25:
  - `D3` (only in `transcript`): `result` is the original event list (no size
    line, because the original passes paths to `size_diff_str`); `wanted` is the
    original `_run_*` run with `size_diff_str` given the integers from the
    case's `sizes` map, so the real `📊 Size: ...` log line appears at the four
    places py:3131/3205/3224/3268 (audio, extract, remove_all, burn — not
    combined; py:3268 is burn).
  - `D5` (in `command` and `burn`): `result.args` is the original argument list;
    `result.logged` and `result.copied` are the original's unquoted
    `" ".join(args)`; `wanted.copied` is `subprocess.list2cmdline(args)` (the
    Windows quoting `CommandLineToArgvW` undoes). `result.logged` stays equal to
    the old joined text because the log line does not change in the port.
  - `D1` (in `burn`, together with D5, so marked `["D1","D5"]`): `result` is the
    word-for-word original M5 command (used by T2 before T10). `wanted.copied`
    is still the D5 quoted command so quoting can be tested on these cases too.
    T10 chooses the repaired filter chains; there is no fixed D1 command in
    `wanted` yet. The generator marks every burn case whose old command fails or
    loses data by the SPEC section 4 table: `master_display`/`max_cll` in the
    command, an 8-bit source (`pix_fmt` without `10`), an image subtitle codec,
    or `'` in the path.
  - `D11` (missing/null `codec_name`): `result` is the original failure (or the
    `.None`/`None` extract name). Everywhere except Extract, `wanted` is the
    original re-run with missing/null codec replaced by the text `"?"`
    (`shown as ? and copied`), so plans and metadata commands copy the stream
    and it is shown as `?`. **In Extract** a stream without a codec name is left
    out; the other streams keep their own number `i` (`0:s:i` and `.i.` in the
    file name). `wanted` is made by calling the original with the codec replaced
    by `"?"` and dropping the entries for those streams from what
    `build_subtitle_extract_commands` returns (`[]` when nothing is left). If
    nothing is left in a job check, the job is Skipped with the original's
    `"No extractable subtitles"` (py:2836, now reachable). This affects
    `outputs`, `command`, `jobs`, `summary` and `transcript`; cases include a
    mixed probe (`mixed_subtitle_codec`, missing first; `mixed_subtitle_codec_last`,
    missing last) and none-left probes (`missing_subtitle_codec`, `null_codec`).
  - `D13` (time fields `nan`, `inf`, `1_0`): in `text`, `result` is Python's old
    value (non-finite floats are JSON strings `"NaN"`, `"Infinity"`,
    `"-Infinity"`); `wanted` is `null` (`Option.None`). In `jobs` and `summary`
    `wanted` is the original run with `parse_time_to_seconds` wrapped to reject
    non-finite values and `_`; the output path keeps the field text (for example
    `Plain.crop_1_0_00-00-20.mkv`).
  - `D19` (subtitle extraction): DVD and DVB subtitles are extracted as `.mks`
    with `-f matroska` (argument order `... -c:s copy -f matroska <out>`); PGS
    stays `.sup` and other codecs keep the original `.<codec>` name. `wanted` is
    the original `build_subtitle_extract_commands` with only that change. It
    can touch `command` (extract), `outputs`, `jobs` and `summary` (the current
    cases change in all but `jobs`); where a case already had `d`/`wanted` (D5,
    D11) the wanted value holds both departures.
  - `D20` (title of a converted track): words that are true of the source only,
    its codec and its channels, are left out, and a source with more than 2
    channels gives `EAC3 5.1`. `wanted` is the original `smart_title` given such
    a title and 6 channels. Copied tracks and commentary keep their title. It
    touches `text`, `plan` (audio) and `transcript` (audio/combined). In `command`
    and `burn` the plan is an input, so those cases keep the original's titles.
    Where a case already had `d`/`wanted` the wanted value holds both.
  - `D21` (channels): converted mono and stereo tracks keep their channels. In
    `plan` such an entry of `wanted` has `"channels":1|2`; without that key it is
    6. In `transcript` the command has `-ac:a:<n> 2`. In `command` and `burn` the
    plan is an input without `channels`, so nothing changes.
  - `D23` (bit rates): a converted track gets 128k, 256k or 640k for 1, 2 or 6
    channels. It touches every case with a mono or stereo track that is made.
  - `D24` (track by language): `wanted` is `_prepare_jobs` with the generator's
    own `f8_find_track` in place of the original's check of the same number.
  - `D25` (covers and fonts): one transformation of the M4 argument lists:
    every `-map 0:v` becomes `-map 0:V`, and a film command that maps subtitles
    (`0:s?` or `0:s:<n>`) gets `-map 0:t? -c:t copy` before the output path. It
    touches the `command` cases for audio, combined, subtitle and remove (not
    extract or crop) and the `transcript` logs for those commands (not extract,
    crop or burn). Burning and removing subtitles do not map fonts; the port's
    burn commands already use `0:V:0` under D1/T10.

### Probe fixtures (`GOLDEN_PROBES`)

Each entry is `{"name": "<fixture>", "json": "<raw ffprobe JSON>"}`. The `json`
string is the raw object that `media.parse_probe(json)` receives: `streams` and
`format` with ffprobe field names (`codec_name` may be absent or `null` for D11;
`side_data_list` has mastering display / content light level / DOVI entries;
durations include missing, `""`, `"abc"`, negative, zero and fractional). Find a
fixture by `name`, take `.json`, then call `media.parse_probe(json)` (T2). The
fixtures cover all M1–M8 branches, including paths/hdr values/attachment/data
streams.

### Flat options object (used by `jobs`, `summary`, `transcript`, `outputs`)

`options` always has these keys and types:

```text
tab                      int 0=Audio 1=Crop 2=Subtitle 3=Combined
dry                      bool
audio_action             str "1".."7"                  (1 Add, 2 Replace, 3 AddDefault,
                                                         4 Strip, 5 KeepOne, 6 OnlyConverted,
                                                         7 ConvertOne)
audio_track              int  (-1 = none selected)
subtitle_action          str copy|ass_to_srt|text_to_srt|extract|keep_one|burn|remove_all
subtitle_track           int
subtitle_burn_track      int
subtitle_crf             str  (typed CQ text, e.g. "15")
combined_audio_action    str "1".."7"
combined_audio_track     int
combined_subtitle_action str copy|ass_to_srt|text_to_srt|keep_one|burn|remove_all
combined_subtitle_track  int
combined_burn_track      int
combined_crf             str
crop_start               str
crop_end                 str
crop_streams             [int]  (stream indices kept/enabled)
```

Map it to the Blood `media.Options`: `tab` enum -> `Tab`; action strings -> the
`AudioAction`/`SubAction` enum variants by name; `*_track`/`burn_track` -> `Option<u64>`
(`-1` -> `.None`, otherwise `.Some(v)`); `sub.cq = subtitle_crf`;
`both_sub.cq = combined_crf`; `both_sub.burn = combined_burn_track` (as Option);
`crop_streams` passes through.

### Group schemas

**`text` (M1).** Each case has `kind` and the input fields for that kind:

| `kind` | input fields | `result` |
| --- | --- | --- |
| `format_duration` | `seconds`: str\|null | str (`"N/A"` etc.) |
| `format_seconds` | `seconds`: number | str |
| `parse_time` | `text`: str | number\|null (D13 old non-finite as strings) |
| `human_size` | `bytes`: str\|null | str |
| `size_diff` | `before`, `after`: str\|null | str\|null |
| `codec_label` | `codec`: str\|null | str (D11 `codec_none`: wanted `"?"`) |
| `language` | `stream`: partial stream object (`tags`) | str |
| `title` | `stream`: partial stream object (`tags`) | str |
| `channel_layout` | `stream`: partial stream object (`channels`) | str |
| `smart_title` | `stream`: partial stream object, `target_codec`: str | str |
| `hms` | `seconds`: number | str |
| `ffmpeg_time` | `line`: str | number\|null |

`size_line(u64,u64)` can only use the `size_diff` cases whose `before`/`after`
are non-negative integer strings (the invalid-input cases document the
original helper; T2 can ignore or keep them as old-only).

`format_duration("inf")` raises `OverflowError` in the original (its `except`
only names `ValueError` and `TypeError`, and `int(float("inf"))` raises
`OverflowError`). The port answers `"N/A"` for it; no case in the golden data
calls the original with `"inf"` because it would crash the generator.

**`plan` (M2/M3).** `kind`: `"audio"` or `"subtitle"`; `probe`: fixture name;
for audio `choice`: `{"action":"1".."7","track":int|null}` (track used only for
5/7; null otherwise); for subtitle `action`: one of the seven action strings
(`copy`, `ass_to_srt`, `text_to_srt`, `extract`, `keep_one`, `burn`,
`remove_all`) and `track`: int|null (used only for `keep_one`).
`result` is an array of original plan objects:
- audio entry: `{"map":int,"codec":"copy"|"eac3","default":bool,"language":str,"title":str}`
  and `"bitrate":"640k"` only when `codec=="eac3"`. Blood `AudioPlan`:
  `eac3 = (codec=="eac3")`, `is_default = default`, others same.
- subtitle entry: `{"map":int,"codec":"copy"|"subrip","language":str,"title":str}`.

D11 cases (`missing_codec`, `null_codec`) have `wanted` from the normalized
probe (`?` and copied).

**`command` (M4).** Common fields: `ffmpeg` (default path with space), `kind`,
plus:
- `audio`: `path`, `out`, `plan` (array of audio plan entries), `has_subs` bool.
- `combined`: `path`, `out`, `audio_plan`, `subtitle_plan` (`null` = copy all
  subtitles, `[]` = strip all, array = per-stream sub plans).
- `subtitle`: `path`, `out`, `plan` (subtitle plan entries).
- `remove`: `path`, `out`.
- `extract`: `path`, `probe` fixture name — use that probe's subtitle streams.
- `crop`: `path`, `out`, `start`, `end`, `streams` (array of int; empty means
  `-map 0`; non-empty means `-map 0:<s>` for each).

`result` is `{"args":[str],"logged":str,"copied":str}` for all kinds except
extract, where it is an array of `{"args":[str],"out":str}` (or an error object,
or the `.None` name, for the D11 old result). `wanted.copied` for D5 is a string,
or for extract an array of strings aligned with `result`. For D11 extract,
`wanted` is the extracted list after dropping no-codec streams (entries may be
`[]`); kept commands still use their original `0:s:i` and `.i.` name.
`has_subs` replaces the truthiness of the original subtitle-stream list;
combined `subtitle_plan=null` replaces `None`, `[]` replaces `[]`.
For D19 extract cases `wanted` has `{"extract":[new entries],"copied":[new quoted
commands]}` (D5+D19) or is the D11 entry list with `.mks` names and `-f matroska`
(D11+D19).

**`burn` (M5).**
- `kind:"cq"`: `text` str -> `result` int (original `_run_subtitle` burn CQ
  validation: `max(0,min(51,int(text)))`, `ValueError` -> 15; hence `"-1"`->0,
  `"52"`->51, `" 7 "`->7, `"15.5"`/`""`->15). The generator obtains these by
  running the original dry burn path, not by hand.
- `kind:"subtitle"`: `ffmpeg`, `path`, `out`, `track` int, `sub_codec` str,
  `video` fixture name (first video stream), `cq` int.
- `kind:"combined"`: same plus `audio_plan` (array of audio plan entries).

Result is `{args,logged,copied}` as in `command`; `d` is `"D5"` or
`["D1","D5"]` with `wanted.copied` as above (see D notes).

**`outputs` (M6).** `path` str, `probe` fixture name, `options` flat object.
`result`: array of full output path strings (original `_result_outputs`), or an
error object (or `.None` path) for D11 missing codec. Test
`media.outputs(path, options, subs)` with the probe's subtitle streams. D11
extract cases have `wanted` with missing/null-codec streams left out; the others
keep `i`; all-left-out gives `[]`.

**`jobs` (M7).** `path`, `probe` fixture name or `null`, `first` fixture name
(preview/first file probe), `options`, `existing` array of full output paths that
exist, and optional `probe_error` (`{"kind":"error","message":str}` or
`{"kind":"called","code":int}`) for a prepare-time `probe_mkv` failure when
`probe` is `null`. `result` is a Job object:
`{"path":str,"state":str,"reason":str,"warning":str,"tracks":str,"output":str}`
where `state` is `"Ready"`/`"Skipped"` (as returned by `_prepare_jobs`), `tracks`
is the `"duration  A:n S:n"` line, and `output` is the comma-joined output
*file names* (not full paths) as the original stores them. For `tab==1` crop,
`path` is the first file and `first` equals the crop probe; for other tabs the
target is checked as a later file with `first` as the preview probe (this is
what `check_job(path, probe, first, options, exists)` receives). `exists` is a
closure over `existing` (`|p| existing.contains(p)` or a set). D11 and D13 cases
have `wanted`; for D11 Extract the old result can be `Cannot inspect file:
'codec_name'` or the `.None` output, while `wanted` is Ready with the kept
outputs or Skipped `"No extractable subtitles"` when none is left. The
`probe_error` cases document the `Cannot inspect file: ...` skip; they have no
parsed `Probe` for `check_job` and are for the Prepare layer.

**`summary` (M8).** `path` str|null, `probe` fixture name|null, `options`,
`existing`. `result` is `{"text":str,"lines":[str]}` (`lines = text.split("\n")`)
or an error object for D11. Compare `media.result_lines(path_opt, probe_opt,
options, exists)` with `result.lines` (or join with `\n` for `text`). D11 and D13
cases have `wanted` in the same `{text,lines}` shape. For D11 Extract with none
left, `wanted` has `"Subtitles: none to extract"` and `"Output: none"`; with a
mixed probe the kept stream's extraction line and output appear.

**`transcript` (R1–R8, original `_run_*`).** Fields:
- `run`: `"audio"|"crop"|"subtitle"|"combined"`.
- `files`: array of full paths; `first_probe`: fixture name for the preview
  `current_info`.
- `probes`: array parallel to `files`; each entry is a fixture name string, or
  `{"error":str}` (a `RuntimeError` raised by the replaced `probe_mkv`), or
  `{"probe_exit":int}` (a `CalledProcessError(code, ["ffprobe"])`). These are
  used by `probe_mkv` during `_run_*` (and during prepare for non-first files
  unless `prepare_probes` is present). On either error entry, optional
  `"cancel":true` calls the original `_cancel` before raising (used for a cancel
  arriving during a probe that then fails).
- optional `prepare_probes`: same shape, overrides the prepare-time probes.
- `jobs`: the prepared Job objects (`_prepare_jobs` result) at the start of
  `_run_*`; their states include `Ready`/`Skipped`, reasons and warnings.
- `options`, `existing`, `sizes` (object full path -> byte count; virtual sizes
  used for D3 wanted), `outcomes`: array of scripted program starts in order
  (dry runs start none, so `outcomes` is `[]`). Each outcome:
  `{"status":"ok"|"fail"|"cancel"|"no_program","lines":[str],"code":int|null}`
  plus optional `"cancel_after":int` on `cancel`, optional `"cancel_at_end":true`
  on `ok`, and `"message":str` on `no_program`. `lines` are the lines the fake
  stderr iterator yields (no trailing newline; blank lines and lines with
  trailing spaces are included in some cases). `code` is the exit code (0 ok,
  non-zero fail/cancel, null for `no_program`). `cancel` makes the fake iterator
  call the original `_cancel` while lines are read (so `kill()` runs and the exit
  code is non-zero); `cancel_at_end` makes `wait()` call the original `_cancel`
  after the process already exited with 0 (so `poll()` is 0, `kill()` is not
  called, and `run_ffmpeg` returns success while `_cancelled` is set);
  `no_program` raises `FileNotFoundError` from Popen. The generator drives the
  original `run_ffmpeg` for real with only `subprocess.Popen` replaced by this
  stand-in.
- `result` and optional `wanted` (D3/D11): an ordered array of events:
  - `{"type":"log","text":str}` — every log append (run_ffmpeg command, stderr
    lines, run_ffmpeg/`_log`/`_finish` messages).
  - `{"type":"status","text":str}` — every `status_var.set`.
  - `{"type":"pct","job":int,"percent":number}` — every `_set_progress` call
    (clamped 0..100; job is `active_job_index`).
  - `{"type":"job","index":int,"tracks":str,"output":str,"status":str,"tag":str}`
    — every `_render_job`/`job_list.item` row (status is `reason or state`, tag is
    the state).
  - `{"type":"finish","success":bool,"msg":str}` — recorded just before the real
    original `_finish(success,msg)` runs; the subsequent status/log/job events
    from `_finish` follow it (the original may recompute `msg`, e.g. the
    `Audio: ... previewed/completed/skipped/failed` summary). `_finish` is not
    stubbed.
  The trace starts at `_run_*` (not `_process`); the original `_prepare_jobs`
  produced `jobs` silently beforehand. D3 cases add size lines in `wanted`. D11
  cases are dry runs; `wanted` is the original run with missing/null codec
  normalized/copied, or for Extract with missing-codec streams dropped from
  `build_subtitle_extract_commands` (no-codec streams left out, kept ones keep
  `i`). When the D11 wanted prepared jobs differ from the original `jobs`
  (`ts_subtitle_d11_extract_mixed_dry`, `ts_subtitle_d11_extract_none_dry`), the
  case also has `wanted_jobs` holding the port's prepared jobs (old result/jobs
  versus wanted events/jobs). D20 adds command logs with `EAC3 5.1` (dry and
  not, audio/combined; combined with D3 has `["D3","D20"]`); D19 adds `.mks`
  extract commands and names in subtitle extract traces.

**`argv` (L3).** `args`: array of strings *without* the program name.
`result`:
- `{"kind":"window"}` for no arguments.
- `{"kind":"audio","mkv":str,"dry_run":bool}`
- `{"kind":"crop","mkv":str,"start":str,"end":str,"dry_run":bool}`
- `{"kind":"help","text":str,"exit":0}` (stdout of original argparse with
  `sys.argv[0]="mkvtoolkit"` and `COLUMNS=80`)
- `{"kind":"wrong","text":str,"exit":2}` (stderr of original argparse).

### Reading golden JSON in a Blood test

Tests live in `*_tests.blood`; `let` bindings are mutable; use `std.json.Cursor`.
The real example in `media/golden_data_tests.blood` is:

```blood
test "golden data can be read by case name" {
    let src = std.bytes.of_str(GOLDEN_TEXT)
    let c = std.json.Cursor.new(src.view_of())
    let .Some(root) = c.next_doc()? else { assert false; return }
    let found = false
    while true {
        let .Some(elem) = root.next_elem()? else { break }
        if elem.field("name")?.as_str()? == "duration_day" {
            assert elem.field("seconds")?.as_str()? == "86400"
            assert elem.field("result")?.as_str()? == "1 day, 0:00:00"
            found = true
        }
    }
    assert found
}
```

`next_elem` returns `Option<Cursor>`; read a field with `.field("x")?` then
`.as_str()?`, `.as_u64()?`, `.as_f64()?`, `.as_bool()?`, `.as_null()?` or
`.opt_*("x")`; arrays use `next_elem()?`; objects use `next_field`/`field`.
`GOLDEN_PROBES` entries hold a `json` string; pass it to `media.parse_probe`.
Every group's count is checked against `GOLDEN_COUNTS` in
`media/golden_data_tests.blood`, and every case name is unique globally.

## Samples (`tools/samples.py`)

`tools/samples.py <folder>` writes into `<folder>` (and uses a temporary folder
for intermediates):

| File | Streams |
| --- | --- |
| `01 DTS + AC-3 café's.mkv` | h264, DTS 5.1, AC-3 5.1 (spaces, accent, `'`) |
| `02 TrueHD 5.1.mkv` | h264, TrueHD 5.1(side), 6 ch — this ffmpeg's `truehd` encoder has no 7.1 layout; 7.1 is covered by the FLAC 7.1 track in 03 |
| `03 FLAC + Opus Crème d'été.mkv` | h264, FLAC 7.1 (8 ch), Opus 2 ch |
| `04 ASS + SRT L'épisode.mkv` | h264, AC-3 5.1, ASS, SubRip |
| `05 HDR10 Mastering L'Écran.mkv` | HEVC 10-bit yuv420p10le, smpte2084/bt2020/bt2020nc, Matroska mastering + light-level side data (via `mkvmerge`), AC-3 5.1, SubRip |
| `06 SDR 8-bit café.mkv` | h264 yuv420p 8-bit bt709, AC-3 2 ch |
| `07 No audio file's.mkv` | h264 only |
| `08 PGS Crème's.mkv` | h264, AC-3 5.1, real PGS (`hdmv_pgs_subtitle`) written byte by byte; one visible 200x100 white rectangle on black from 0 to 2 s, checked by CPU overlay |
| `09 Cover + ASS font L'été.mkv` | h264, DTS 5.1, AC-3 5.1, ASS subtitle, PNG cover attachment (`attached_pic` 1), and a Windows TTF font copied to the temporary folder and attached as `arial.ttf` (or fallback font); not committed |

`mkvmerge` is required for sample 05; if missing, `samples.py` stops with a
clear message instead of quietly making a file without mastering data.
`samples.py` ends by probing every file and checking the expected streams,
channels, layouts, HDR tags/side data, durations 2-5 s, the PGS picture, and
that sample 09 has one film video, one cover and the font attachment with its
file name; any difference exits 1.

## Blood traps we actually hit

- `let mut` is rejected (`old_syntax`): locals are mutable with plain `let`.
  This applies to `std.json.Cursor` too (`let c = std.json.Cursor.new(...)`;
  `c.next_doc()?`, `root.next_elem()?` work).
- `std.json.Bad` cannot be built as `fail std.json.Bad {}` (private fields ->
  `missing_struct_field`). Use `assert false; return` in an `else` branch of a
  test (and a `return 0` default in a helper).
- `blood check` compiles `*_tests.blood` too, so an error in a generated test
  string shows up in `check` as well as `test`.
- Test names become identifiers in the namespace: a test named `"a"` collided
  with `fn a` (`duplicate_definition`). Use descriptive test names.
- Sibling test files in the same package/namespace can share `pub const`s (the
  golden constants are in separate `golden_data_*_tests.blood` files); a const
  file with no test is accepted by `check`/`test`.
- `blood lint` prints advice for the fetched `ui` packages; ignore that (and
  `tools/check.sh` filters it to findings on our own packages plus a count).
- PowerShell's console encoding is cp1252 and can display UTF-8 data as `?` or
  replacement characters in `Select-String`/inline here-strings; the files are
  UTF-8. Use `sys.stdout.reconfigure(encoding="utf-8")` in Python scripts that
  print data with emoji/Japanese/arrows, and use the full Python path.
- `std.json.Cursor.new` borrows bytes; keep the `std.bytes.of_str` source in a
  local (`let src`) while the cursor is used. `std.bytes.Bytes` is created by
  `std.bytes.of_str`; pass `src.view_of()` to the cursor.
- Python's original `mkvtoolkit.py` reads `.mkvtoolkit_config.json` beside it at
  import; after import, set `o.FFMPEG` and `o.FFPROBE` to the py:37-38 defaults
  before generating golden data. Its `Path.exists` also depends on the machine;
  the generator patches it to a case's `existing` list and never reads real
  files.

## Coverage and decided contract/data notes

`tools/golden.py --coverage` currently reports only three uncovered executable
lines in the original, all in `_run_subtitle` (py:3297-3299):

```text
self._log(f"[{idx+1}/{total_files}] ⚠ Resulting subtitle plan is empty — skipping.\n")
self._mark_job(idx, "Skipped", "No subtitles in output")
continue
```

They are unreachable from the Subtitle tab / Combined tab inputs: `extract`,
`burn` and `remove_all` take their own branches; `keep_one` validates the
selected track first and returns early when invalid, otherwise its plan has one
entry; with nonempty `sub_streams` and an ASS/SSA or text track present,
`ass_to_srt`/`text_to_srt` (and programmatic `copy`) produce a nonempty plan for
every stream; an empty subtitle list is caught at py:3176-3179 before the else
branch. No case can reach the empty-plan check.

Decided contract and data rules (implemented in T1):

- `@derive(Copy)` on `media.AudioChoice` is approved and is in both
  `spec/contract/media/types.blood` and `media/types.blood`; lint no longer
  reports `unmarked_copy` for it.
- `cq_of` clamps with `max(0, min(51, int(text)))` and returns 15 only when
  parsing fails (`-1` -> 0, `52` -> 51, `" 7 "` -> 7, `"15.5"`/`""` -> 15). The
  original clamps, golden `burn` `kind:"cq"` holds the original values, and the
  SPEC section 5 comment was corrected by the orchestrator.
- D11 Extract: a subtitle stream without `codec_name` is left out of Extract;
  other streams keep their original `i` (`0:s:i` and `.i.` in the name); if none
  remains the job is skipped with `"No extractable subtitles"` (py:2836, now
  reachable). Elsewhere D11 stays `?` and copied. Wanted values use the original
  with codec `?` and those entries dropped.
- D1's repaired burn command is chosen by T10; T1 stores the old command in
  `result` and the D5 quoting in `wanted.copied` (D1 cases are marked
  `["D1","D5"]`), not a D1 command.
- `size_line(before: u64, after: u64)` cannot represent the original
  `size_diff_str` invalid/negative/null string inputs; those remain in `text`
  for documentation only.
- TrueHD 7.1 was dropped from the samples because this ffmpeg's `truehd` encoder
  supports at most 5.1(side); sample 02 is TrueHD 5.1 and sample 03 carries a
  FLAC 7.1 track for the 7.1 -> `-ac 6` case.
- `format_duration("inf")` raises `OverflowError` in the original; the port
  answers `"N/A"` (no golden case calls the original with `"inf"`).
