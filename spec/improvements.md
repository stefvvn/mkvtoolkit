# Improvements for 0.3

The owner asked for all of these on 2026-12-29. This file wins over `spec/redesign.md` and `SPEC.md` where they differ.
The shared types are already in `media/types.blood` and `app/types.blood`, and every new message has a stub handler.
A task fills the stubs it owns. Only the orchestrator changes the types; if one does not fit, say so in the report.

## Requirements

**N1. Unfinished files are never under their final name.** The worker lets ffmpeg write `<final name>.mkvtoolkit-part`, checks that file, and only then renames it.
- `media.part_name(path)` makes the name. `film_command` puts `-f matroska|ass|srt|sup` before every output whose path ends in `.mkvtoolkit-part`; the format comes from the extension before it. Commands with final names stay byte for byte what they are, so "Show the commands" shows commands that can be used.
- An old part file of the same name is the app's own leftover: delete it before the start.
- A rename must never replace a file. If the final name was taken meanwhile: with "Add a number" take the next free number for all of the film's files and send `WritesTo`; otherwise the film fails with "<name> is already there" and its part files go.
- A film that fails the check fails as before, but its files stay under the part name and the reason says so: "… The file is kept as <part name>". Cancel and ffmpeg errors delete the part files.
- If one of several renames fails, the ones already done stay, the film fails and says which file.
- The command line (`audio`, `crop`) is not changed.

**N2. The PC stays awake during a run.** `Effect.KeepAwake { on }` when a run starts and when it ends (done, failed, cancelled). `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)`, off with `ES_CONTINUOUS`. The display may sleep.

**N3. Closing during a run asks first.** `WM_CLOSE` (✕, Alt+F4, taskbar) while a run is on is held back and becomes `Msg.AskClose`; `Modal.Closing` opens (over any other modal, which it closes properly).
- Title "Stop converting?", text "2 films are not finished. The film at work starts over next time." Keys: "Keep converting" (focus, Escape) and "Stop and close".
- `CloseAnyway` sends `Effect.CloseWindow`. If the run ends while the question is open, the question closes and the window stays.
- Without a run the window closes at once. Windows shutting down (`WM_QUERYENDSESSION`, `WM_ENDSESSION`) is never held back.

**N4. A failure says why, and logs stay.**
- `media.failure_reason(lines: [str]) -> str`: the most telling line of ffmpeg's last lines, without its `[... @ 0x...]` prefix, at most 200 characters; "FFmpeg error" when there is none. A line that names a cause ("No space left on device", "No capable devices found", "Invalid data found when processing input") beats "Conversion failed!" and "Error opening output files".
- Each run writes its log, as it happens, to `<log_folder>/<YYYY-MM-DD HH-MM-SS>.txt`, UTF-8, with ffmpeg's lines. The 30 newest are kept; only files with such a name are ever deleted. A log that cannot be written never stops a run. Uninstalling removes the folder with the settings.
- The Log panel gets a key "Open log folder" beside "Copy log"; it is off while there is no folder.

**N5. A track the TV plays already is used.** A sound track the TV does not play has a *twin* when another track the TV plays has the same language (not `und`), is also commentary or also not, and has at least as many channels as the converted track would have (1, 2, or 6). Best twin: E-AC-3 first, then more channels, then the earlier one.
- `tv_plan` keeps a track with a twin as it is instead of converting it, and if the star was on it, the star goes to the twin.
- If the star is on the twin already there is nothing to do for that track, and the film can count as "Already plays". Titles go by what is still missing: "This film plays on your TV" when every unplayable track has a twin and the star is right.
- With only the star moved: title "Your TV can't play the TrueHD sound", line "starts with the AC-3 sound instead", body "The film starts with the English AC-3 5.1 track, which your TV plays. The TrueHD track stays."

**N6. Formats by channels and bit depth.** New sound codes `flac_stereo` and `opus_stereo` (Settings: "FLAC stereo", "Opus stereo"): FLAC or Opus with 1 or 2 channels plays; `flac` and `opus` mean any number. Unknown channels count as more than two. Both new ones are off at the start: the player's documentation says they play, the owner's own TV has not been tried. VP9 with 10 or more bits does not play whatever is ticked, as 10-bit H.264: "10-bit VP9 video will not play on your TV".

**N7. The picture can be converted.** `FilmPlan.encode` makes HEVC of the whole picture with the encoder, colour and quality settings of an exact cut (NVENC). Never chosen by itself.
- `can_encode(probe) -> bool` in `media`: there is a picture and it is not Dolby Vision profile 5, whose colours would be wrong.
- MPEG-2, VC-1 and H.264 go through `bwdif=mode=send_frame:deint=interlaced`, which only touches interlaced frames.
- `tidy_plan` drops `encode` without a picture or when it cannot be done. `work_of`, `same_plan`, `keeps_all`, `film_check`, `expected_film`, `warning_text` (no "will not play" for a picture that becomes HEVC; Dolby Vision is lost) and the words know it. `plan_like` carries it over only to films whose picture the TV does not play. Name: `.edit`.
- A film left out for its picture says: "Converting the picture to HEVC would help. It is in the film's menu." (not for profile 5).
- The film's menu: "Convert the picture to HEVC", with a tick, when `can_encode`.

**N8. Track rules.** `TvFormats.rules`. `tv_plan` applies them only to a film it makes again anyway (something else to do): sound and subtitles in other languages than the listed ones become Remove, and commentary goes when `commentary` is false. Tracks with language `und` are not touched by the lists of languages. A rule that would leave no sound that is not commentary is not applied to the sound at all. A star on a removed track goes to the first one that stays (a twin or converted track in the first listed language first). Two- and three-letter codes and both forms of a language (`ger`/`deu`, `fre`/`fra`) are the same language.
- `media.language_codes(text) -> (Vec<str>, Vec<str>)`: known codes and unknown words from "English, jpn"; `media.language_list(codes) -> str` the other way.
- Settings card "Tracks": "Keep sound in" and "Keep subtitles in" (fields, placeholder "All languages"), "Keep commentary" (tick), and the line "Only for films that are converted anyway." Save says "I don't know the language 'Englsh'" and does not save.
- Config: `"tracks": {"sound": [], "subs": [], "commentary": true}`.

**N9. The new file can take its source's place.** Only ever when asked.
- Offered for a Done film whose plan has no cut and keeps the picture, whose new film is on the source's drive and is still there: in the film's menu "Replace the original…", and in More "Replace the originals…" for all such films. Not during a run.
- `Modal.Replace`: title "Replace the original?" or "Replace 3 originals?"; text "The original goes to the Recycle Bin and the new file gets its name.", with several "The originals go to the Recycle Bin and the new files get their names." Up to five names, then "and 4 more". Keys "Cancel" (focus) and "Replace".
- For each: check that both files are there and that the wanted name (`<source without extension>.mkv`) is free or the source itself; source to the Recycle Bin with `IFileOperation` (`FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_WANTNUKEWARNING`: Windows itself asks before it would delete for good); go on only when it is gone and nothing was aborted; rename the new file without replacing anything. Any failure leaves the new file as it is and says why.
- Afterwards the film's `path` and `outs.film` are the new path, `replaced` is true, badge "Done", line "In the original's place, 17.9 GB". It is not offered again.

**N10. Better sound from lossless sources.** Settings, card Output: tick "1024 kbps for lossless 5.1 sound". `Saving.high_sound`, config `output.high_sound`. TrueHD, FLAC, PCM, ALAC and DTS-HD MA that become 5.1 then get 1024k; everything else stays. `film_command` gets a last parameter `high_sound: bool`. The command line is not changed.

**N11. Lost height sound is said.** When TrueHD Atmos or DTS:X becomes E-AC-3 and the original is not kept, the body says "Atmos is lost." or "DTS:X is lost.".

**N12. The cut takes little room until it is used.** Without a cut the strip is one row: "Whole film, 1:46:12" and a key "Cut…" (`cut-open`). `OpenCut` opens the strip of today; "Whole film" closes it again. A film with a cut always shows it. The quality field stands in a row of its own whenever the picture is encoded (burn, exact cut, N7), also without a cut. The room goes to the tracks. On the film page the tracks come first and the cut below them, as in the Workbench.

**N13. Films without work are out of the way.**
- "Already plays on your TV" and "Already converted" have headings that fold: a chevron, the name and the number ("Already plays on your TV  12"). While nobody pressed one, they are folded when a film needs converting or was converted by the last run ("Done") and open otherwise. Keyboard: the heading takes focus, Enter and Space toggle. In the Workbench's list the same two headings (and only those) appear and fold.
- Search: Ctrl+F, or a key with a magnifier in the bar when there are more than 12 films, opens a field in the bar (`search`); Escape empties and closes it. It keeps the films whose name has all typed words, in any case. Groups without a match have no heading, folded groups open while something is typed. No match: "No film is called that".
- `order_of` stays all films, and runs, names and the go key go by it. `seen_order(s)` is what is shown; views, `Seen`, arrows and `in_sight` go by that. 2000 films stay under 8 ms a frame.

**N14. "For my TV | My own" goes.** In its place, in both layouts at the right of the title: nothing while the plan is the TV's, and the key "Undo my changes" (`undo`) when it was changed by hand.

**N15. Clearer words.** Where-key: "Save beside each film", "Save in Films". A film whose only obstacle is that its own new file exists (`Check.there`) is in the group `Converted`, "Already converted", badge "Converted", line "Sintel.tv.mkv is already there".

**N16. Wide windows.** In the Workbench, when the right side is at least 980 wide, sound and subtitles stand side by side as on the film page, with the Workbench's words, and no picker is more than 340 from its track's name.

**N17. Films are read four at a time.** `Ask.ReadMany` with up to 16 films, those in sight first; the look desk reads four at once, answers each as it is ready, then `ReadsOver` once, also when killed. The film that is open is read alone and first, as before.
- Cache: `<settings folder>/cache/probes/<hash of the lower-case path>.json` holds path, size, time of change, ffprobe's path and its JSON. It is used only when all of them match. Broken or foreign entries are read past and written again. Over 5000 entries the oldest go. The check at the start of a conversion always asks ffprobe. Uninstalling removes it with the settings.

**N18.** Films are converted one after another, on purpose: the disk is the limit.

**N19. `perform_convert` takes a `Platform`** (a struct of the closures) and is split into steps with one way out for a cancel.

**N20. `tools/release.py`** does what a release needs, and only with `--publish` anything leaves this computer.

**N21. The gallery's films reach Done, Failed, Running and Waiting through `State.on`** with the worker's real events, and its reasons are ones the app can say.

## For every agent

- Read `AGENTS.md`, this file's requirements for your task, and the code you change, before writing. `blood guide traps` when something odd happens.
- You work in a checkout of your own on a branch of your own. Other agents work at the same time in others; keep to the files your task names. A small change elsewhere that is needed to compile is fine; say so in the report. Never edit `media/types.blood` or `app/types.blood`.
- The computer is shared: one `blood` command at a time, single tests while you work (`blood test '<name>' --engine native`), the whole suite only before handing back. At most one ffmpeg at a time.
- The 8 ms test ("2000 films: only cards in sight …") can fail when the computer is busy. Run it alone again; report it only if it fails alone three times.
- Every new rule gets a test that fails without it. Existing tests that say the opposite of this file are changed, not deleted; name them in the report.
- Never open a window, take the focus, use the clipboard, or touch the owner's files. Test files only below `E:\mkvtoolkit-test\<your task>\`, small, deleted at the end.
- Finish with `blood check --all-errors`, `blood lint` (nothing new in our packages) and `blood test`, then commit everything on your branch: plain message, no `Co-Authored-By`, no tool names. Do not push, merge or touch other branches.
- Report in at most 40 lines: branch and commit, what is done for each requirement, tests added, tests changed and why, what is not done or differs, and the last lines of the final check and test.
