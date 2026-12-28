# T24: what became of the tests at 4c3a9ce

Task T24 removed the old window (`app/pages.blood`, the old `app/view.blood`,
`app/modals.blood` and the old parts of `app/state.blood`) and changed the app
test files for the new contract. Every test at `4c3a9ce` in every
`app/*_tests.blood` file that changed is listed below with what it protected
and where that protection went: moved to another test file (or a renamed test
in the same file), gone with the old window for a stated reason, or left for a
later task.

Counts of the files at base `4c3a9ce` (the command was run on `t24`):

```powershell
$base = '4c3a9ce'
git diff --name-only $base -- 'app/*_tests.blood' | ForEach-Object {
    $f = $_
    git cat-file -e "${base}:$f" 2>$null
    if ($LASTEXITCODE -eq 0) {
        $n = (git show "${base}:$f" | Select-String -Pattern '^test "').Count
        "$f : $n"
    }
}
```

| File at 4c3a9ce | Tests |
| --- | ---: |
| `app/audit_tests.blood` | 11 |
| `app/config_tests.blood` | 11 |
| `app/drawn_tests.blood` | 24 |
| `app/enabled_tests.blood` | 2 |
| `app/gather_tests.blood` | 4 |
| `app/main_tests.blood` | 8 |
| `app/memory_tests.blood` | 10 |
| `app/state_tests.blood` | 34 |
| `app/t20_tests.blood` | 9 |
| `app/top_tests.blood` | 5 |
| `app/types_tests.blood` | 1 |
| `app/updates_ui_tests.blood` | 12 |
| `app/work_new_tests.blood` | 12 |
| `app/work_real_tests.blood` | 4 |
| `app/work_tests.blood` | 13 |
| **All 15 changed files** | **160** |

The five files named in the T24 brief hold 80 of these 160:
`state_tests` 34, `audit_tests` 11, `drawn_tests` 24, `t20_tests` 9,
`enabled_tests` 2. The other ten hold the other 80. Every one of the 160
tests is marked exactly once below: moved + gone + for later = 160.

## app/state_tests.blood (34)

| # | Test | Mark and what it protects |
| ---: | --- | --- |
| 1 | browse chosen files and probe events follow the window | for T29 — R4 adding files, reading a film, and ignoring stale probe answers; held by `state adds films, reads one, holds one look and drops stale answers` |
| 2 | dropped files and folders are gathered and ignored while processing | for T29 — R4 drops and adds; gathering itself stays tested in `gather_tests.blood`; held by `state adds films, reads one, holds one look and drops stale answers` |
| 3 | process alerts without a file and asks Prepare with a copy of the moment | gone, because the old Process/Prepare/Review flow is removed; R10 disables the go key with nothing to convert |
| 4 | cancelling a check that was just done frees the window | gone, because the old busy Preparing check and review are removed; T28/T29 cover Cancel in R11 |
| 5 | a run gets the options its jobs were checked with | gone, because one global Options snapshot is replaced by each film's own plan and Order |
| 6 | new files or another tab close a review whose jobs are gone | gone, because tabs and the Review panel are removed |
| 7 | a file that cannot be read leaves no timeline of the one before | for T29 — a film that cannot be read is Left out and its old cut/preview state is cleared; held by `an unreadable film clears old open state and queues its alert behind Settings` and `a film open on unreadable keeps nothing of its old cut or preview` |
| 8 | prepared jobs open review or the no ready alert, and review dismissal keeps reasons | gone, because Review and "No ready files" leave the reasons on the list as Left out (R4.3) |
| 9 | events during a run update progress, jobs, logs, command and end states without doubles | for T29 — R11 stages and event handling, with T28's worker events; held by `a run changes stages, ignores late answers, cancels and re-runs` |
| 10 | dry run success sets Done for two seconds, opens console and enables Copy | gone, because Dry Run, the console page and Copy Command as the old window had them are removed |
| 11 | cancel with two jobs waiting marks cancelled and not run, and late terminal events settle | for T29 — R11.3 Cancel returns the film at work and the waiting ones to Ready; held by `a look ended while reading is asked again, and two waiting films cancel` |
| 12 | changing page after a run clears jobs and marks crop files after the first | gone, because tabs, the crop-only first file and the queue are removed; any film can be cut (R1.5) |
| 13 | track pickers start empty, reset on load and action picks, and ignore late track clicks | gone, because the old action pickers are replaced by each track's plan menu (R1, R9.1) |
| 14 | CQ text edits reach the options and leave the run copy alone | for T29 — the CQ field of a film's plan is carried in its Order without changing a run; held by `CQ is carried in the order and a run's films cannot be edited` |
| 15 | typed times move handles but stay as typed; dragged handles write HH:MM:SS | for T29 — R8 cut fields and grips update each other; T30 draws the cut strip; held by `fields, grips, keyframes and the open film's picture wait for a rest` |
| 16 | crop streams, dry run, scrolling and summary timing | gone, because crop stream checkboxes, Dry Run and RESULT are removed; leaving tracks out is part of the plan (R1) |
| 17 | copy command and log, flash timers and modal toggles | for T33 — "Show the commands" and "Show the log" with Copy log and the bar's `said`; T27 keeps the timers (test: "later timers wait together and due ones go"); held by `Commands copies the commands of three films as media.as_copied gives them`, `Log panel shows 5000 lines fast, scrolls through the state and copies with a steady width` and `bar shows the list words, said or the film page, and its keys send their messages` |
| 18 | settings follow the original buttons, save and verify, and save affects the next ask | moved to `settings_tests.blood` ("settings follow the original buttons, save and verify, and save reaches the config") |
| 19 | tips wait 450 ms, hush on a press, and reset on another control | for T29 — State's tip hushing with the new Msg; the pure 450 ms rules stay in `tips_tests.blood`; held by `tips hush on a press and reset on another control` |
| 20 | every namespace event in every busy state leaves a known state and nothing sticks | for T29 — every Event in every Busy and Modal leaves a known state; held by `all Events in every Busy and Modal leave a known state` |
| 21 | golden transcript events give the original final status, log and jobs | for T28 — R11.6 keeps the old log lines; the old transcript event bridge is gone — held by `work_convert_tests.blood` "convert run of three with the second failing finishes all in order with one Finished"; the old golden transcript event bridge is gone with the old tabs and `run_one`/`run_crop` (its data is left for T34). |
| 22 | a job that writes to another name than prepared shows it | for T29 — the new `WritesTo` event updates a film's outs; T28 decides names taken meanwhile; held by `a run changes stages, ignores late answers, cancels and re-runs` |
| 23 | convert starts with both groups on ForTv and sends the Combined tab options | for T25 — the starting plan is `tv_plan`; old tabs/actions are gone; held by `media/film_tests.blood` "film tv_plan starts every film as ForTv with both sound and subtitles" |
| 24 | every audio action of the convert page sends the original tab's options | gone, because the old audio actions and tabs are removed; their effects are `AudioDo` and `tv_plan` in T25 |
| 25 | every subtitle action of the convert page sends the original tab's options | gone, because the old subtitle actions and tabs are removed; their effects are `SubDo` and `tv_plan` in T25 |
| 26 | both groups changed and Extract send the Combined and Subtitle tabs | gone, because the old pages, tabs and actions are removed |
| 27 | choosing neither group turns Process off and says what to do | gone, because the old Process button and actions are removed; the go key's off state is R10.3 in T29/T33 |
| 28 | TV format check boxes edit the settings form, save with the config, and reset | moved to `settings_tests.blood` (same name, adapted to the new `State.tv` and settings form) |
| 29 | gathered files replace or extend the list, and why goes to the status | for T29 — R4 always adds films and puts the reason in `said`; gathering stays tested in `gather_tests.blood`; held by `a finished film leaves the list on adding, and a failed film can go again` and `state adds films, reads one, holds one look and drops stale answers` |
| 30 | removing files keeps the selection and probes the new first, clearing resets the start state | for T29 — R4 taking films off and taking all off, keeping the open film and scroll where possible; held by `empty list returns to the start state, keeping layout settings and log` and `state adds films, reads one, holds one look and drops stale answers` |
| 31 | retry checks only failed rows from the whole list and maps the subset run back to its rows | gone, because Retry and the review/queue rows are removed; a failed film can simply be converted again (R11.3) |
| 32 | pace reads as minutes, hours and less than a minute, and resets per job and at the end | for T28 — R10.2 pace reading from ffmpeg's speed/time; T27 and T33 show it (T27 delivery test: "events from both desks reach the state") — worker `Pace` events held by `work_convert_tests.blood` "convert pace is smoothed and sent at most twice a second" and `work_real_tests.blood` "real ffmpeg sends a pace reading while it runs"; the words are T33, held by `bar keys hold their places while words, a run and percentages change`. |
| 33 | output folder settings edit, save, warn about a missing folder, and reset | moved to `settings_tests.blood` ("layout, folder and numbering are remembered and saved with the settings") |
| 34 | taskbar and notification effects follow a run, and open folder picks a completed output | for T27 — taskbar, notification and Show in folder wiring; T33 has the menu entry (test: "taskbar, notification and Show in folder wiring"); the menu entry is held by `film menu shows R9.2 and leaves out rows that would be off, with danger on Take off` and `footer shows where, the new file, Use for all films, Cancel and the go key with their tips` |

## app/audit_tests.blood (11)

| # | Test | Mark and what it protects |
| ---: | --- | --- |
| 1 | the window keeps looking until every answer was given and taken | for T28 — the Desk's open asks plus a pending answer count as work — held by `work_convert_tests.blood` "Desk at_work counts open asks and pending answers as work". |
| 2 | chosen files arrive although something before them was cancelled | for T28 — Kill ends a look but a Gather still answers with the chosen files — held by `work_convert_tests.blood` "a killed Gather still answers with the chosen files". |
| 3 | an answer for Add adds and one for Browse replaces, in any order | gone, because the old Gather `add` flag is removed; R4.1 always adds |
| 4 | Retry reads the first film again when it could not be read | gone, because Retry is removed; reading films again is R4 in T29/T28 |
| 5 | Settings stay open when a film cannot be read, and the alert follows them | for T29 — a reading failure queues its alert after Settings/preview (`modal_next`); held by `an unreadable film clears old open state and queues its alert behind Settings` |
| 6 | a film whose reading was cancelled with something else is read again | for T29 — R4.2 a look that ended (LookEnded) is asked again if still wanted; held by `a look ended while reading is asked again, and two waiting films cancel` |
| 7 | an underscore in a number stands between digits | gone, because the old window memory's CQ values went with the old window; `media.cq_of` and `human_size` stay covered by media golden tests |
| 8 | RESULT promises no file for a film that would be skipped | gone, because RESULT is removed; R5's words and a film's Check replace it (T25/T29) |
| 9 | RESULT keeps its own words for an output that exists and a track not chosen | gone, because RESULT is removed; check reasons live in `Check.why` (T25) |
| 10 | a choice that opens a card asks to bring it into sight | gone, because scrolling cards and `ShowCard` are removed; menus are sheets inside the window (R9, T33) |
| 11 | the status line speaks of the Convert page, not of the original's tab | gone, because the old tab names and status line are removed; the bar says R10's words (T29/T33); held by `bar shows the list words, said or the film page, and its keys send their messages` |

## app/drawn_tests.blood (24)

| # | Test | Mark and what it protects |
| ---: | --- | --- |
| 1 | view sends the message of every control across pages and pickers | gone, because the old pages, actions and pickers are removed; each new view task tests its own controls (T26, T30–T33) |
| 2 | off controls send nothing when idle without files or command | for T29 — R10.3 enabled rules (go key, Cancel, Use for all); T26's parts tests cover off controls themselves; held by `enabled rules follow the list, the film page, files-only and reading` and `use for all needs a changed plan and another film that can take it` |
| 3 | settings, review and alert panels send their messages and keep focus inside | moved to `panels_tests.blood` ("Settings, preview and alert panels send their messages and stay in the window"; Review is gone) |
| 4 | window layout at 700x650, 820x780 and 1600x1000 keeps chrome and page in view | for T31 — the new window at the three sizes; T30/T32/T33 check their own pieces at those sizes; T32's pieces held by `workbench rail is 214 wide at 820 and 260 at 2560, and detail is capped at 1100`; T31 held by `shelf keeps the 14 pt edge and fits at 700, 820 and 1600` and `shelf shows 0, 1 and 5 films with three columns at 700 and more columns at 2560` |
| 5 | window layout with many tracks and 300-character title stays inside and scrolls details | for T30 — a film page with many tracks and a long title stays inside and scrolls; held by `film_tests.blood`: `film page keeps the order and measures at 700x650, 820x780 and 1600x900`, `long Japanese titles and track names end in an ellipsis with a full tip`, `many tracks scroll inside the page while the picture and cut strip stay` |
| 6 | Tab reaches on controls in reading order, skips off ones, and arrows change tab and time | for T26 — keyboard reach of every new control; cut strip arrows are T29/T30; held by `controls_tests.blood`: "new controls press by mouse and keyboard; off controls send nothing", "menu moves by arrows, picks, closes, fits each corner and scrolls when long", "off controls draw dimmed, send nothing and are skipped by Tab"; `timeline_tests.blood`: "timeline draws, accepts pointer drags, and arrows move the focused handle" |
| 7 | tooltips of the original are attached and long names end in an ellipsis with a tip | for T31 — long names and tips on cards and the list; T32/T33 use the same rule; T32 held by `workbench long names end in an ellipsis and carry the full path as a tip`; T31 held by `long names and lines are cut and show all of it as their tip` |
| 8 | view draws unchanged state with no idle motion and no pending frame | for T31 — every new view draws unchanged state with no motion or pending frame (T30/T32/T33 follow it); T32 held by `workbench places do not move on hover, focus, picture or percentage`; T31 held by `the shelf rests: the same state gives the same Seen and no pending frame` |
| 9 | window margins hold at minimum size and panels fit | for T33 — bar, footer and panels stay inside the margins at the minimum size; T31/T32 follow them; T32 held by `workbench rail is 214 wide at 820 and 260 at 2560, and detail is capped at 1100`; T33 held by `panels stay below the bar and inside 700 by 650, and Settings scrolls its cards`, `footer fits 700 by 650 with long folder and film names` and `header free places are where nothing can be pressed at every content and width` |
| 10 | a crop review counts the first file only and speaks of the options that were checked | gone, because the Crop tab/Review is removed; every film has its own cut (R1.5) |
| 11 | the details say what is going on while there is nothing to show | gone, because the Details card and "No file loaded" are removed; the empty state says R6.4's words (T31/T32) |
| 12 | a small window shortens the details before the console, a large one shows more of everything | gone, because the Details card and console layout are removed; Commands and Log are panels (T33) |
| 13 | convert page draws both groups, the extract note and the choose-something tip | gone, because the Convert page, its groups and its tip are removed; plans live on the film (T30/T32) |
| 14 | details mark tracks the TV does not play in words | for T30 — film page/Workbench show T25's words and warnings; T32 uses the same words; T32 held by `workbench rows show every stage and film words, gold only when it needs converting`; T30 held by `film_tests.blood`: `long Japanese titles and track names end in an ellipsis with a full tip` and `a failed film shows its reason and Show the log, and a running film shows its tube` (the page draws `film.words` title and body; the words themselves stay in T25's tests) |
| 15 | crop page and details leave a cover picture out | for T25 — cover pictures stay out of the film's picture and track plan; held by `media/film_tests.blood` "film a cover picture stays out of the film plan and commands" |
| 16 | both groups of the Convert page are in sight at the smallest window | gone, because the Convert page's two groups are removed |
| 17 | one file queue and the first three choices of both Convert groups fit at 700x650 | gone, because the queue and old action choices are removed |
| 18 | queue rows show full paths and reasons, track notes, and the action buttons send messages | for T31 — cards/lines carry the reason, badge and line; T32's rows do the same; T32 held by `workbench rows show every stage and film words, gold only when it needs converting` and `workbench long names end in an ellipsis and carry the full path as a tip`; T31 held by `every stage has its badge, ink and line, and the running card has a tube and no close mark` and `long names and lines are cut and show all of it as their tip` |
| 19 | Settings output card controls work and the fixed card order keeps all fields in sight at 700x650 | moved to `panels_tests.blood` (Settings controls and buttons); card scrolling stays in T33, held by `Settings Layout card is first, draws both layouts and changes the window at once` and `panels stay below the bar and inside 700 by 650, and Settings scrolls its cards` |
| 20 | progress keeps a fixed label and bar width when pace appears | for T33 — the bar's run text (`12 min left · 3.4×`) and the go key's percentage keep a fixed place; held by `bar keys hold their places while words, a run and percentages change` and `footer keys hold their places when words, a run and a percentage change` |
| 21 | everything under the header keeps the same edge | for T31 — the 14 pt edge under the bar across body, footer and panels; T32/T33 follow it; T32 held by `workbench rail is 214 wide at 820 and 260 at 2560, and detail is capped at 1100`; T31 held by `shelf keeps the 14 pt edge and fits at 700, 820 and 1600` |
| 22 | T20 crop page Cut choices, keyframe line, Start there and reserved height | for T30 — R8 cut strip rows, "Really starts at…", Start there and reserved height (state in T29); held by `film_parts_tests.blood`: `cut_strip keeps its rows and presses fields, modes, whole film, note and quality`, `the keyframe note reads Really starts at ... with its tenths and has a full tip when cut short`, `cut_strip without a length shows the sentence and still edits its fields`, `cut_strip changes never move the other controls` |
| 23 | T20 preview button and panel send their messages, show Why and fit the picture | moved to `panels_tests.blood` (Preview panel Earlier/Later/close; the track menu's Preview entry is T30/T33); T33 the track menu's Preview entry is T30/T33, held by `subtitle track menu adds Preview only while Burn is chosen`) |
| 24 | no panel reaches the bar or the window's lower edge | for T33 — question/panel sheets stay below the bar and inside the window; held by `panels stay below the bar and inside 700 by 650, and Settings scrolls its cards` |

## app/t20_tests.blood (9)

| # | Test | Mark and what it protects |
| ---: | --- | --- |
| 1 | F1 keyframe lookup waits for the start, is dropped when stale, and Start there does not loop | for T29 — R8 debounced keyframe lookup, stale answer drop and Start there without another ask; held by `fields, grips, keyframes and the open film's picture wait for a rest` and `wrong and late answers for every kind of look never leave looking stuck` |
| 2 | F1 exact cut is unavailable without a video stream and nothing is looked up then or during a run | for T29 — R8 exact cut off without a picture and while a run is on; held by `without a picture the exact cut is refused and keyframes are not looked up` and `CQ is carried in the order and a run's films cannot be edited` |
| 3 | F3 preview opens, steps earlier and later, and drops answers for another file or track | moved to `preview_state_tests.blood` ("preview opens, steps earlier and later, and drops the answer for a film that is gone") |
| 4 | F3 NoPreview shows in the panel, closing cancels a look, and stale pictures are deleted | moved to `preview_state_tests.blood` ("NoPreview shows in the panel, closing ends a look, and stale pictures are deleted") |
| 5 | F1 exact crop runs the NVENC command, keeps mastering data after success, and checks without keyframe lead | for T28 — running an exact cut, keeping mastering data and checking without keyframe lead; builders stay in `media/exact_tests.blood` — held by `work_convert_tests.blood` "convert fast cut checks with the keyframe lead and exact cut without it" (checks without keyframe lead and calls keep) and `work_real_tests.blood` "real exact cut on an HDR sample keeps mastering and light data". |
| 6 | F1 keyframe timer replaces an older wait while other timers stay | for T27 — Later timers replace an older keyframe wait and keep the others (test: "F1 keyframe timer replaces an older wait while other timers stay") |
| 7 | F3 preview files are deleted whether decoding works or fails | for T27 — main's LoadPreview deletes its temporary file on success and failure (test: "F3 preview files are deleted whether decoding works or fails") |
| 8 | F3 closing the program deletes a preview picture still waiting in the outbox | for T27 — shutdown deletes preview files left in the worker's outbox (test: "F3 closing the program deletes a preview picture still waiting in the outbox") |
| 9 | F3 a preview that was closed sends no answer and leaves no file | for T28 — the worker's closed-preview drop and R4.2 LookEnded handling — held by `work_tests.blood` "Desk.kill ends a running Read, Preview and Keyframe" (one `LookEnded`, no `PreviewIs`/`NoPreview`) and `work_convert_tests.blood` "temporary picture names do not collide and live in the temporary folder". |

## app/enabled_tests.blood (2)

| # | Test | Mark and what it protects |
| ---: | --- | --- |
| 1 | buttons are on as in the original | for T29 — the new enabled rules (can_change, can_convert, can_cancel, can_use_for_all, go_tip) replace the old Browse/Process/Cancel switches; held by `enabled rules follow the list, the film page, files-only and reading` and `use for all needs a changed plan and another film that can take it` |
| 2 | button and progress texts follow the settled page, run and flash | for T29 — go_label, run_share and flash words; the bar's full running text is T33, held by `bar keys hold their places while words, a run and percentages change` and `the go key says its words, fill and tip in each state`; held by `enabled rules follow the list, the film page, files-only and reading` and `run share counts by length and films without a length take the average` |

## app/config_tests.blood (11)

All eleven remain in `app/config_tests.blood` under the same names, adapted only from the removed `OutputSettings` to `media.Saving`.

| # | Test | Mark and what it protects |
| ---: | --- | --- |
| 1 | config missing file gives defaults | moved to `config_tests.blood` (same name; C1/C2 defaults for each key) |
| 2 | config bad json, bad utf8 and non-object give defaults | moved to `config_tests.blood` (same name; unreadable config falls back) |
| 3 | config missing, empty and odd keys fall back separately and unknown keys are ignored | moved to `config_tests.blood` (same name; per-key fallback and unknown keys) |
| 4 | config utf8 bom is skipped | moved to `config_tests.blood` (same name; BOM reading) |
| 5 | config save matches python json dump and reads back | moved to `config_tests.blood` (same name; config write format and round trip) |
| 6 | config failed write is ignored | moved to `config_tests.blood` (same name; save failures do not throw) |
| 7 | config round trip with the original _save_config and _load_config | moved to `config_tests.blood` (same name; C3 compatibility with Python) |
| 8 | tv settings fall back alone when damaged and keep empty lists | moved to `config_tests.blood` (same name; F7 TV format lists and fallback) |
| 9 | output settings fall back alone when damaged | moved to `config_tests.blood` (same name; media.Saving folder/numbering fallback) |
| 10 | settings save writes output beside tv and keeps the file readable by the original | moved to `config_tests.blood` (same name; output key saved) |
| 11 | settings save writes tv beside the original keys and both programs read it | moved to `config_tests.blood` (same name; tv key and original readability) |

## app/gather_tests.blood (4)

All four remain in `app/gather_tests.blood` under the same names; only the `gather(paths, mine)` call changed to the new Ask/Event without the old `add` flag.

| # | Test | Mark and what it protects |
| ---: | --- | --- |
| 1 | gather walks subfolders in Explorer order and keeps only the video extensions | moved to `gather_tests.blood` (same name; F9 folder walk, order, supported extensions) |
| 2 | gather leaves out own outputs of a folder source, but a directly named file is taken | moved to `gather_tests.blood` (same name; F9 own outputs and direct files) |
| 3 | gather says why nothing was usable, and handles a missing or deep folder | moved to `gather_tests.blood` (same name; F9 reasons and deep folders) |
| 4 | gather handles a link loop and caps at 2000 files in memory | moved to `gather_tests.blood` (same name; F9 limit and symlink loop) |

## app/main_tests.blood (8)

Seven tests remain in `app/main_tests.blood` (with the new Effects and Busy/Flash values where needed); the old run-in-window test became the real hidden-window read-and-close test.

| # | Test | Mark and what it protects |
| ---: | --- | --- |
| 1 | config lives beside the program, from its own path | moved to `main_tests.blood` (same name; C1 config path beside exe) |
| 2 | a new window loads the TV formats from the config file | moved to `main_tests.blood` as "a new window loads the TV formats and saving from the config file" (TV formats and per-key fallback) |
| 3 | a new window loads the output folder and numbering from the config file | moved to `main_tests.blood` (same name; output folder/numbering load) |
| 4 | file and executable dialogs use the original titles and filters | moved to `main_tests.blood` (same name; dialog titles, filters and window spec) |
| 5 | later timers wait together and due ones go | moved to `main_tests.blood` (same name; Later timers) |
| 6 | wait time is 33 ms while busy, long while idle, sooner for timers and tips | moved to `main_tests.blood` (same name; loop wait and tip timing) |
| 7 | every effect becomes the action main carries out | moved to `main_tests.blood` (same name; Effect-to-Action mapping, new Effects included) |
| 8 | hidden window runs a dry run, a real audio job, a cancel and a close | moved to `main_tests.blood` as "hidden window starts, reads a small file and closes without a run" (starts hidden, reads a real small file through work, closes; old run parts are R11 in T27/T28) (T27 close tests: "hidden window starts, reads a small file and closes without a run", "closing for an update closes the hidden window and both desks stop") |

## app/memory_tests.blood (10)

All ten remain in `app/memory_tests.blood`; the first four are renamed for the new `WindowMemory` fields, the rest keep their names (data adapted to `media.Saving` and the new layout/place fields).

| # | Test | Mark and what it protects |
| ---: | --- | --- |
| 1 | window memory round trip keeps every field and the original still reads the paths | moved to `memory_tests.blood` as "window memory round trip keeps layout and place, and the original still reads the paths" (R12.3 layout/place, original still reads paths) |
| 2 | missing and damaged window values fall back alone | moved to `memory_tests.blood` as "missing and damaged window values fall back alone and old keys are read past" (R12.3 fallback, 0.1.0 keys ignored) |
| 3 | new window restores choices without tracks, files, times or Dry Run | moved to `memory_tests.blood` as "new window restores the layout and place, with no files or run" (remembered layout/place, no films or run) |
| 4 | Save writes the window memory and Reset leaves its place alone | moved to `memory_tests.blood` as "Save writes the layout and place and Reset leaves the place alone" (saved window key and Reset keeping place) |
| 5 | closing writes the memory and found PATH programs stay unsaved until Save | moved to `memory_tests.blood` (same name; save on close and unsaved PATH programs) |
| 6 | typed but unsaved paths are not written on closing, and a failed write is ignored | moved to `memory_tests.blood` (same name; typed paths stay unsaved, failed write ignored) |
| 7 | an installed copy shows its manifest version and a plain copy the source version | moved to `memory_tests.blood` (same name; F6 version shown) |
| 8 | startup finds programs on PATH only when no config names them and the defaults are missing | moved to `memory_tests.blood` (same name; F6.7 PATH lookup) |
| 9 | a fresh window with missing programs opens Settings at the first Browse | moved to `memory_tests.blood` (same name; first start opens Settings/focus) |
| 10 | quiet check runs at most once a calendar day for an installed copy | moved to `memory_tests.blood` (same name; F6 quiet daily check) |

## app/top_tests.blood (5)

All five remain in `app/top_tests.blood` under the same names; only the old Review panel in the keys test became an Alert panel.

| # | Test | Mark and what it protects |
| ---: | --- | --- |
| 1 | header name, update button and keys stay apart at 700, 820 and 1600 with and without an update | moved to `top_tests.blood` (same name; bar layout and update offer) |
| 2 | the drawn window keys lie exactly where part_at says | moved to `top_tests.blood` (same name; window keys hit boxes) |
| 3 | window keys work over Settings and Review while a press beside the panel closes it | moved to `top_tests.blood` (same name; keys over Settings and an Alert panel now) |
| 4 | every window key has a name for screen readers and a tip | moved to `top_tests.blood` (same name; keys accessible names and tips) |
| 5 | the embedded header icon is a PNG at all three window scales | moved to `top_tests.blood` (same name; header icon data) |

## app/types_tests.blood (1)

| # | Test | Mark and what it protects |
| ---: | --- | --- |
| 1 | the contract can be made and passed on | moved to `types_tests.blood` as "the redesign contract can be made and passed on" (constructs State, FilmPlan, Order, Ask, Event, Msg and Effect; a new profile test was added) |

## app/updates_ui_tests.blood (12)

Eleven remain in `app/updates_ui_tests.blood`; the old queue-tail test went with the queue.

| # | Test | Mark and what it protects |
| ---: | --- | --- |
| 1 | the Updates card shows the right words and tips in every state | moved to `updates_ui_tests.blood` (same name; update card wording, sizes and off states) |
| 2 | the new effects map to what main carries out | moved to `updates_ui_tests.blood` as "the effects main carries out cover the update and window actions" (OpenUrl, FocusBrowse, ScrollSettings, SaveWindow) |
| 3 | the header offer appears only for an installed copy with a newer version | moved to `updates_ui_tests.blood` (same name; F6 header offer) |
| 4 | update messages open the releases page, the header opens Settings, and a run turns them off | moved to `updates_ui_tests.blood` (same name; update actions and run lockout) |
| 5 | Settings draws the Updates card last and the header shows the update button | moved to `updates_ui_tests.blood` (same name; panel card order and header button) |
| 6 | check messages, quiet once a day, and interrupted checks made again | moved to `updates_ui_tests.blood` (same name; quiet/asked checks and retry) |
| 7 | download messages, cancel, ready package and the save-before-apply handoff | moved to `updates_ui_tests.blood` (same name; download state and close order) |
| 8 | Convert during a download ends it and says so in the card | moved to `updates_ui_tests.blood` (same name; ConvertAll cancels a download with its reason) |
| 9 | fetch update rejects too short, wrong hash and cancel, and accepts a checked package | moved to `updates_ui_tests.blood` (same name; update package checks) |
| 10 | a new ask ends a quiet or asked check at once and it is made again later | moved to `updates_ui_tests.blood` (same name; worker interruption of updates) |
| 11 | a download that finishes just after Cancel or Convert does not close the window | moved to `updates_ui_tests.blood` (same name; late UpdateReady handling) |
| 12 | emptying the queue keeps the kind of cut for the next film | gone, because the queue and global window choices are removed; each film has its own cut (R1.5) |

## app/work_new_tests.blood (12)

The kept helpers are tested now (names that differ only in case, the live folder probe, starting reasons and free space); the Convert-side worker tests are for T28.

| # | Test | Mark and what it protects |
| ---: | --- | --- |
| 1 | F4 two sources with one output name are numbered or the second is skipped in Prepare | for T28 — R11 names taken by another film: numbering or the second film Left out — held by `work_convert_tests.blood` "convert two films with one name get numbers together, case-insensitively" and `work_real_tests.blood` "real convert numbers two same-named films and skips a vanished folder or full drive". |
| 2 | F4 Extract numbers all outputs of one job with the same number in Prepare | for T28 — saved subtitle files of one film share one number — held by `work_convert_tests.blood` "convert a prepared name is kept while free and WritesTo numbers all outputs together". |
| 3 | F4 existing output is numbered at the start, D18 removes the name really used, and a missing folder skips | moved to `work_new_tests.blood` as "F4 starting a job skips an existing output or a missing folder" (kept helper work_start_reason; numbering and D18 run deletion are T28) |
| 4 | F4 a prepared name is kept while it is free, and the window hears of another one | for T28 — WritesTo when a prepared name was taken meanwhile — held by `work_convert_tests.blood` "convert a prepared name is kept while free and WritesTo numbers all outputs together". |
| 5 | F4 names that differ only in case are one file | moved to `work_new_tests.blood` (same name; work_prepare_one/work_path_in case-insensitive claimed names) |
| 6 | F4 live folder check sees missing folders and leaves no probe file behind | moved to `work_new_tests.blood` (same name; live_folder_problem checks writable folder and cleans its probe file) |
| 7 | F11 free space skips with needed and free amounts, uses Crop's share, and never checks Extract | moved to `work_new_tests.blood` as "F11 free space skips with needed and free amounts and uses Crop's share" (work_needed_bytes and work_start_reason; the Extract run rule is T28) |
| 8 | F11 checks output afterwards, logs Checked only in real runs, and keeps a failed file | for T28 — checking each output, Checked log only in real runs, failed file kept — held by `work_convert_tests.blood` "convert checks the film and every saved file, keeping a failed check's files" and `work_real_tests.blood` "real short output from a stand-in ffmpeg fails the check, is kept and names its length"; Dry Run is gone from the window and worker, so Checked appears in every worker run. |
| 9 | F11 mastering step is logged before the output check on a good burn | for T28 — D17 mastering line before the Checked line — held by `work_convert_tests.blood` "convert logs the mastering line before the check and passes the image flag". |
| 10 | F8.3 the run uses the job's track when set and the option's number otherwise | for T28 — per-job chosen track beats the fallback — gone: each film's `Order` carries its own plan and tracks, so there is no per-job track fallback to a global option; chosen tracks are held by the `media` film tests and `work_convert_tests.blood` "convert a film with no audio and an ASS subtitle maps no audio". |
| 11 | F2 the worker sends smoothed pace at most twice a second and none in a dry run | for T28 — R10.2 Pace events, smoothing and dry run — held by `work_convert_tests.blood` "convert pace is smoothed and sent at most twice a second" and `work_real_tests.blood` "real ffmpeg sends a pace reading while it runs"; Dry Run is gone from the window and worker (only the command line keeps `--dry-run`), so there is no worker dry-run case. |
| 12 | Combined and Audio Leave and ForTv accept an empty audio plan and map no audio | for T28 — Leave/ForTv may make no audio track — held by `work_convert_tests.blood` "convert a film with no audio and an ASS subtitle maps no audio" and `work_real_tests.blood` "real convert a silent film with an ASS subtitle to SRT maps no audio". |

## app/work_real_tests.blood (4)

All four are Convert-side real runs; they are for T28.

| # | Test | Mark and what it protects |
| ---: | --- | --- |
| 1 | F4 and F11 real runs cover a vanished folder, two same names, numbering, and a full drive stand-in | for T28 — real names, numbered outputs, vanished folder and free-space failure — held by `work_real_tests.blood` "real convert numbers two same-named films and skips a vanished folder or full drive" and `work_convert_tests.blood` "convert full drive fails before ffmpeg with needed and free amounts". |
| 2 | F11 a real short output from a stand-in ffmpeg is Failed, kept, and named with its duration | for T28 — output check fails a short file, keeps it and names the length — held by `work_real_tests.blood` "real short output from a stand-in ffmpeg fails the check, is kept and names its length". |
| 3 | Combined without audio and with an ASS subtitle runs for Leave and ForTv | for T28 — real combined run with no audio plan and an ASS subtitle — held by `work_real_tests.blood` "real convert a silent film with an ASS subtitle to SRT maps no audio". |
| 4 | F2 real ffmpeg sends a pace reading while it runs | for T28 — real ffmpeg Pace event — held by `work_real_tests.blood` "real ffmpeg sends a pace reading while it runs". |

## app/work_tests.blood (13)

The worker run and D18 tests are for T28. The kept worker pieces are tested now: Desk.kill ordering, killing running Read/Preview/Keyframe, perform_read's single answer, and cancel/quit stopping ffmpeg.

| # | Test | Mark and what it protects |
| ---: | --- | --- |
| 1 | every golden transcript case gives the original events in order | for T28 — R11.6 log lines and the old transcript event mapping (golden transcript goes with T28) — held for R11.6 log lines by `work_convert_tests.blood` "convert run of three with the second failing finishes all in order with one Finished" and `work_real_tests.blood` "real convert run of three with the second changed fails it and finishes the others"; the golden transcript event mapping is gone with the old tabs and `run_one`/`run_crop` (data left for T34). |
| 2 | crop keeps output on success and removes it on fail, cancel or cancel at end | for T28 — D18 cut output removal on failure/cancel — held by `work_convert_tests.blood` "cancel at the end of ffmpeg still deletes fresh outputs" and "cancel during ffmpeg deletes the film and every saved file of the film at work"; a successful film keeps its outputs in "convert run of three with the second failing finishes all in order with one Finished" (unified Convert replaces crop's own run). |
| 3 | an output that exists at run time is skipped and never touched | for T28 — D18 existing output at run time is left alone — held by `work_convert_tests.blood` "convert an existing output or vanished folder fails before running and is left alone" (the worker now marks it Failed because the redesign has no Skipped stage). |
| 4 | audio removes only its own fresh output, never the source | for T28 — D18 removes only the job's owned output — held by `work_convert_tests.blood` "cancel during ffmpeg deletes the film and every saved file of the film at work" (asserts the source is not removed) and "convert run of three with the second failing finishes all in order with one Finished" (only the failing film's fresh film output is removed). |
| 5 | extract removes only the command that failed or was cancelled | for T28 — D18 for one failed saved subtitle while earlier files stay — gone as separate commands: the redesigned one ffmpeg run writes the film and all saved files (R2.1); held by `work_convert_tests.blood` "cancel during ffmpeg deletes the film and every saved file of the film at work" (cancel removes every fresh output) and "convert checks the film and every saved file, keeping a failed check's files" (a failed check keeps all). |
| 6 | remove, burn, subsfix and combined remove their fresh outputs on fail and cancel | for T28 — D18 for the other Convert outputs — held for the unified Convert by `work_convert_tests.blood` "cancel during ffmpeg deletes the film and every saved file of the film at work", "cancel during mastering deletes the film and files made before it" and "convert run of three with the second failing finishes all in order with one Finished" (the old per-tab outputs are gone). |
| 7 | kill ends asks added before it and not one added right after | moved to `work_tests.blood` (same name; Desk.kill numbering, adapted to queued Convert asks) |
| 8 | real cancel and quit stop ffmpeg, remove partial output and return work | moved to `work_tests.blood` as "cancel and quit stop ffmpeg and return work" (cancel a running Picture ffmpeg and quit it; the old job output deletion is T28) |
| 9 | real Desk.kill cancels a running Probe and a running Prepare | moved to `work_tests.blood` as "Desk.kill ends a running Read, Preview and Keyframe" (running look killed on a named pipe; Probe became Read, Prepare replaced by Preview and Keyframe) |
| 10 | probe answers one event for success, errors and cancellation | moved to `work_tests.blood` as "perform_read answers exactly one event for success, errors and cancellation" (success, Exit, Failed, probe cancel and killed each answer once) |
| 11 | prepare reuses the first probe, keeps going after a failed file and marks Crop extras | for T28 — R11.4 re-reads each film at the start of a run; unreadable films are handled in groups in T29 — held by `work_convert_tests.blood` "convert a film changed since it was read fails with the message and the next runs" and `work_real_tests.blood` "real convert run of three with the second changed fails it and finishes the others"; unreadable films are handled in groups by T29. |
| 12 | real runs on small files cover audio, subtitle, combined, crop, dry and existing outputs | for T28 — real runs for the new film plan and saved files — held for the new plan by `work_real_tests.blood` "real convert sample makes one film and two saved subtitle files checked by ffprobe", "real convert run of three with the second changed fails it and finishes the others", "real cancels at every step leave waiting films and their files alone" and "real exact cut on an HDR sample keeps mastering and light data"; the old tabs and Dry Run are gone (only the command line keeps `--dry-run`). |
| 13 | a burn that went well is handed on for its HDR10 data, before the size | for T28 — D17 mastering data after a good burn, logged before the size — held by `work_convert_tests.blood` "convert logs the mastering line before the check and passes the image flag"; the exact-cut half by `work_real_tests.blood` "real exact cut on an HDR sample keeps mastering and light data". |

## New test files and what stayed

`app/settings_tests.blood`, `app/preview_state_tests.blood` and
`app/panels_tests.blood` are the new homes for Settings, preview state and the
Settings/preview/alert panels. `app/work_new_tests.blood` and
`app/work_tests.blood` were recreated with the kept helper and look/Desk tests
listed above; `app/main_tests.blood` keeps the seven main tests and the new
hidden read-and-close test. New tests not counted in the 160 include
`perform_read`'s success/error/cancel check in the kept work file, the profile
test in `types_tests.blood`, and the hidden-window setup tests added while
rewriting.
