# The redesign: two layouts, one plan for each film

The window of 0.1.0 is the original's with Phial's materials: 17 actions as radio buttons, one choice for all files, a RESULT box, a review,
a console. The owner chose a new one on 2026-12-28 from three mockups: **Shelf** and **Workbench**, both, with a switch in Settings.
`spec/improvements.md` (N1 to N21, 2026-12-29) holds later changes to the requirements below and wins where it differs.

This file is the authority for tasks T24 to T35. Where it differs from `SPEC.md` it wins; `SPEC.md` sections 1, 4 and 6 (purpose,
facts, rules for subagents) hold as they are. The old window can be read with `git show v0.1.0:app/<file>`.

| Section | Content |
| --- | --- |
| 1 | What changes, in short |
| 2 | Requirements R1 to R12 |
| 3 | Where every old feature went |
| 4 | Facts already proven |
| 5 | Interfaces |
| 6 | Measures and looks |
| 7 | Tasks T24 to T35 |
| 8 | Order, and how to delegate |

**The mockups** are in `spec/mockups`: `shelf.html`, `workbench.html` (open them in a browser, they can be clicked), `common.css` with every colour and
size, and pictures: `shelf-films.png`, `shelf-film.png`, `shelf-converting.png`, `shelf-empty.png`, `workbench.png`. One CSS pixel is one point. They show the look and the order of
things; where this text says otherwise, the text counts. The film pictures in them are drawings that stand for real frames.

---

## 1. What changes

1. **Each film has a plan of its own**: one choice for each track, and a cut. It starts as "make it play on my TV", so most people change nothing.
2. The 17 actions, the two pages, the review, RESULT and Dry Run go. What they could do stays (section 3).
3. Two layouts over the same state. Shelf: films as pictures, a click opens a film's page. Workbench: films at the left, the chosen one's tracks at the right.
4. Films can be added, looked at and changed while others are being converted.

---

## 2. Requirements

### R1. The plan of a film (`media`, pure)

`media.FilmPlan` in `spec/contract/redesign/media_film.blood`.

1. **Sound**, for each track: Keep, Convert (E-AC-3, D20, D21, F12), Both (the original, then the converted one), Remove.
   Convert and Both are offered for any track that is not E-AC-3 already, not only for DTS, TrueHD, FLAC and Opus.
2. **Subtitles**, for each track: Keep, ToSrt (text that is not SRT already), Burn, File, Remove. At most one is Burn: choosing it for another sets the first back to Keep. The others stay in
   the film when one is burnt; the original dropped them.
3. **File** saves the track beside the film, and it stays in the film too. ASS and SSA are saved as `.ass`, as they are (the original turned them into SRT); SRT, WebVTT and mov_text as `.srt`;
   PGS as `.sup`; DVD and DVB as `.mks` (D19). Other codecs do not offer File.
   The name is `Film.eng.srt`, which Plex reads as English; a second one of that name is `Film.eng.2.srt`, one without a language `Film.track1.srt` (the track's number on the page).
4. **The star** is the track a player starts with, one for sound and at most one for subtitles. Only a track that stays can have it; when its track is removed or burnt, the first one that stays
   gets the sound's star, and the subtitles' star goes. With Both the converted one is meant. All other marks (forced, commentary, for the deaf) stay as they were.
5. **The cut** has a start, an end, and Fast or Exact (F1). With a burn it is always exact, since the picture is encoded anyway.
6. **The picture** can be left out (Crop could do that).
7. Moving a star is a change of its own: a film with nothing else to do is made again for it. MP4's text subtitles that are kept become SRT in the new film, and teletext is left behind with a warning:
   ffmpeg writes neither into an MKV file and would give up on the whole film. Burn is only offered for subtitles ffmpeg knows.
8. `tv_plan(probe, tv)` is F7's repair: tracks the TV does not play become E-AC-3 or SRT, all others are kept; the star stays where the file has its default, or goes to the first sound track.
9. `tidy_plan` makes any plan hold these rules and the file's number of tracks. Whoever changes a plan calls it.
Later changes: `spec/improvements.md` N5 to N8, N10 and N11 (twins, stereo formats, picture to HEVC, track rules, 1024 kbps, lost height sound).

### R2. One plan, one command

1. One `ffmpeg` run makes the film and all saved subtitles. It reads a film of 50 GB once, where Extract read it once for each track.
2. `work_of(probe, plan)`: Nothing, FilesOnly (only subtitles are saved, no film is made), Film.
3. **Names**, beside the source or in the chosen folder:

   | Plan | Name |
   | --- | --- |
   | as `tv_plan` gives it | `Film.tv.mkv` |
   | with a burn | `Film.burned.mkv` |
   | changed otherwise | `Film.edit.mkv` |
   | nothing but a cut | `Film.crop_<start>_<end>.mkv`, `:` as `-` |
   | one of the first three, with a cut | `Film.tv.crop_<start>_<end>.mkv` |
   | a saved subtitle | `Film.<language or track<i>>.<i>.<ext>`, as Extract named it |

   F4 holds: skip or number, all names of one film with the same number, never overwrite.
4. **Why a film cannot be converted** (`Check.why`), the first that is true: "Nothing is left of the film"; "The end must be after the start"; "The end is past the end of the film"; "There is no picture
   to burn subtitles into"; "<name> is already there"; "Another film on the list makes <name>". F7.3's warnings and "Dolby Vision is lost when the picture is encoded" are warnings.
Later changes: `spec/improvements.md` N1, N4 and N15 (part files, failure reasons, Converted).

### R3. The same choice for other films

`plan_like(from_probe, from_plan, here_probe, tv)` carries a plan over, by F8's rule for the same track:

1. Each track of the other film gets what its counterpart in the first film has (`find_track(here, from, i)`), if it can be done with its codec; otherwise what `tv_plan` gives it.
2. A track without a counterpart gets what `tv_plan` gives it; but Remove, when tracks of that kind were removed from the first film and at most one was kept. So "only English" means only English there too,
   and a first film without subtitles takes none from the others. If that would leave a film silent, the track most like the star stays, or else all of them, as `tv_plan` has them.
3. The star goes to the track whose counterpart has it. Quality and "no picture" are carried over. A cut is not; the other film keeps its own.
4. A film whose plan is `tv_plan`'s after this was not changed: it stays in its group and is not counted. `said`: "Used for 4 films; 1 has no track like it" · "No other film has a track like it" · "The other films need no change".

### R4. Films on the list

1. Dropping and "Add films" always add (F9: folders, order, doubles, own outputs, at most 2000). Finished films leave the list then. `.edit` joins the names F9 knows as the app's own.
2. **Two workers.** The first converts and updates. The second gathers and reads films, takes pictures, finds keyframes and makes the burn preview. So all of that works during a run. The state
   keeps at most one `Read`, `Picture` or `Keyframe` with the second worker and picks the next when the answer comes, in this order: the keyframe or picture of the open film; reading films in
   sight; reading the others; pictures of films in sight. A closed preview or a newer wish ends what is under way
   (`KillLook`); what was ended answers `LookEnded`, and is asked again if it is still wanted.
3. **Groups**, in this order. Within a group films keep the list's order. A run never moves a film to another group.
   - "Needs converting": every film changed by hand, so that a card does not jump away while one works on it; and every other film whose `Work` is not Nothing and whose `Check.why` is empty. Only films with work and without a `why` are counted and converted.
   - "Already plays on your TV": nothing to do and no warning.
   - "Left out": unreadable, something the TV does not play and the app cannot repair, or a `why` such as an output that is there.
   - "Reading": not read yet.
4. New TV formats in Settings give every film a new plan, but those changed by hand.
5. The open film, the scroll place and the menu survive a change of the list when their film is still there. A film that could not be read says so on its card; no panel opens for it.
Later changes: `spec/improvements.md` N2, N3, N4, N9, N13, N15, N17 and N18 (awake, closing question, logs, replacing the original, folding and search, reading four at a time, one film after another).

### R5. What the window says of a film (`media.film_words`)

| | Text |
| --- | --- |
| Badge, on the picture | The codecs that get replaced, without doubles: `DTS-HD`, `FLAC, Opus`, `DTS, Opus +1`. Plays: `Plays`. By hand without such a track: `Changed`. Left out: `Left out` |
| Line, under the name | At most two of these, in this order, joined by ", ", a capital only at the start: "English subtitles burnt in" · "sound becomes E-AC-3 5.1" or "2 tracks become E-AC-3" · "subtitles become SRT" · "cut to 0:12:00" · "picture left out" · "2 tracks left out" · "1 subtitle saved" · "starts with Japanese" · "English subtitles on at the start". Nothing to do: "Nothing to do". Left out: the reason |
| Title, on its page | "Your TV can't play the DTS-HD sound" · "Your TV can't play 2 of the 3 sound tracks" · "Your TV can't play any of the sound tracks" · "Your TV can't show the ASS subtitles" · changed by hand: "Your own choice" · "This film plays on your TV" · left out: the reason |
| Body | One sentence for each thing the plan does ("It becomes E-AC-3 5.1.", by hand "English becomes E-AC-3 5.1." "3 sound tracks become E-AC-3." "English is also added as E-AC-3 5.1." "The English subtitles are burnt into the picture." "2 tracks are left out." "2 subtitles are saved as files."), then what happens to the rest: "The picture and everything else are copied without loss." · "The picture is encoded again, the rest is copied." · "The film itself stays as it is." · "No new file is needed." A warning is the last sentence. Left out: one sentence on what that means |

1. A film with nothing to do and a warning, such as a picture the TV does not play, is left out, and the warning is its reason.
2. Codec names come from `codec_label`, but DTS and TrueHD say more when ffprobe's `profile` does: "DTS-HD", "DTS:X", "TrueHD Atmos". `Stream.profile` is new.
3. One is "1 track", more are "2 tracks". Languages by their English names; an unknown one is "Track 2".
Later changes: `spec/improvements.md` N5, N7, N8, N11 and N15.

### R6. Shelf

1. **Films.** Groups with a heading and cards in columns; an empty group has no heading. A card: picture, badge at its lower left, length at its lower right, name, line. A press anywhere on it opens the film.
   Only what is in sight is drawn; the list scrolls by wheel, Page Up/Down, Home/End and its bar.
2. Pointed at or focused, a card has a brighter rim and ✕ at the picture's upper right: "Take off the list. The file stays." Delete does the same. A right click opens the film's menu (R9).
3. **One film** (`shelf-film.png`): back key and name in the bar; picture, title, body and "HEVC, 4K, HDR10" / "18.4 GB, 1:46:12"; the cut strip; sound and subtitles side by side. The tracks scroll when they need
   more room, the rest stays. Escape, the back key and the mouse's back button return to where the list was.
4. **Nothing added** (`shelf-empty.png`): "Drop your films here", "You'll see which ones your TV can't play, and why.", key "Choose films". Workbench shows the same.
5. While files are dragged over the window nothing changes: the toolkit does not hear of them.
Later changes: `spec/improvements.md` N12, N13 and N14.

### R7. Workbench

1. **Left**, 214 pt (260 from a width of 1100): the films in the groups' order without headings, a hairline between groups. A row: picture 64 x 36, name, badge as a second line, gold when it needs converting.
   A press picks the film, Up and Down pick the next. ✕, Delete and right click as on the Shelf.
2. **Right**: name, "HEVC, 4K, HDR10, 18.4 GB, 1:46:12", and at the right "For my TV | My own": it shows whether the plan was changed; "For my TV" undoes the changes, "My own" cannot be pressed and lights up by itself.
   Below, the title and body of R5 in one line of at most two. Then a table "In the film → In the new file": star, language and title, codec, arrow (gold when something changes), what is made. Then the cut strip. All of it scrolls together if it has to.
3. The picker's words differ from the Shelf's, since they stand under "In the new file": Same, E-AC-3 5.1, Both, Left out; SRT, Burnt in, Same + file.
4. One film on the list, or none open: the first is shown, and stays the one that is shown when it changes its group.
Later changes: `spec/improvements.md` N12, N13, N14 and N16.

### R8. The cut strip, in both layouts

1. A tube as long as the film with two grips, filled between them; the parts cut away are dark. `app/timeline.blood`'s rules stay (1 s apart, arrows, typing moves the grips and the other way round); its ticks and labels go.
2. Below it one row that is always there, so nothing moves: the start's field, in the middle "Whole film" or "Keeps 0:12:00", the end's field. With a cut also "Fast | Exact" and a key "Whole film".
3. Fast says in a second line that is always reserved: "Really starts at 0:11:58, 2 s earlier" with the key "Start there" (F1.2). Exact and burn show the quality field in its place, with the tip of 0.1.0.
4. 150 ms after a grip or a field came to rest, the film's picture shows that place: the end's when the end was moved last. Every other picture of a film, on a card, in the rail and on the page of one without a cut, is taken a tenth into it, ten minutes at most, since a film begins with black.
5. A film without a length has no tube: the row says "This film does not say how long it is", and the fields still work.
Later changes: `spec/improvements.md` N7 and N12.

### R9. Menus

One menu at a time, in a sheet beside what was pressed, inside the window. Arrows, Enter, Escape, a press elsewhere closes it; the current choice is gold with a tick. It lies over everything but panels and the window's keys.

1. **A track**: its choices in the order of R1, in the Shelf's words: "Keep", "Convert to E-AC-3 5.1", "Keep and add E-AC-3", "Remove"; "Keep", "Convert to SRT", "Burn into the picture", "Keep and save as a file", "Remove". While Burn is chosen, "Preview…" (F3).
   What cannot be done is not offered.
2. **A film**: Open · Convert only this film · For my TV again · Leave the picture out (with a tick) · Show in folder (the new file once there is one) · Take off the list.
3. **Where** (footer): Beside each film · the chosen folder · Choose a folder…. It counts at once and is remembered.
4. **More** (⋯ in the bar): Show the commands · Show the log · Take all films off the list.
Later changes: `spec/improvements.md` N7 and N9.

### R10. Bar and footer

1. **Bar**: icon; Shelf's film page: back key and name; otherwise what the list says; update offer; "Add films" (not on a film's page of the Shelf); ⋯; ⚙; the window's keys. What the list says: "MKV Toolkit" without films ·
   "Reading 12 films …" · "3 of 5 films need new sound for your TV" (only sound), "3 of 5 films need converting" · "All 5 films play on your TV" · "3 of 5 films play on your TV" with some left out · with one film "This film needs new sound for your TV", "This film plays on your TV" · in a run "Converting 2 of 3 · 12 min left · 3.4×" · afterwards "3 converted", "3 converted, 1 failed". `said` takes its place for 6 s. It gives way before the keys do.
2. **Footer**: where-key ("Beside each film", or the folder's name); with a film open the name of its new file; "Use for all films" (R3; on when the plan was changed and there are others; `said`: "Used for 4 films; 1 has no track like it"); Cancel during a run; the **go key**.
3. **The go key**: "Convert 3 films", on the Shelf's film page "Convert this film", with FilesOnly alone "Save the subtitles". It fills with the texture and says "47%" during a run, for the whole run, by the films' lengths. Nothing to convert but something done: "Show in folder".
   Off while films are being read, with the tip "Still reading 12 films", and with nothing to convert ("Convert"). On a film's page only that film counts.
4. A press converts at once. There is no review: every card already says what will happen, and nothing is ever overwritten.

### R11. Running

1. The films of "Needs converting" that are Ready or Failed go to the worker in the list's order. Each becomes Waiting, Running, then Done or Failed. A film in a run cannot be changed or taken off: "Not while it is being converted".
2. Running: a tube over the foot of the picture fills, with the percentage. Workbench: along the row's foot, 3 pt. Waiting: badge "Waiting". Done: badge "Done" in gold, line "Sintel.tv.mkv, 17.9 GB". Failed: badge "Failed" in red, line with the reason; the film's page has a key "Show the log". A Done film's page says "Done: Sintel.tv.mkv, 17.9 GB" there.
3. Cancel: the film at work and the waiting ones are Ready again, `why` "Cancelled". D18 holds. A failed film can simply be converted again. A Done film is not converted
   again until something is changed on it, which makes it Ready.
4. The worker reads each film again first. Other tracks than planned for: Failed, "The film was changed since it was read".
5. F2, F4.4, F10, F11, F12, T12's mastering data and D15 hold. F11's count of tracks comes from the plan.
6. The log keeps its lines ("=== [1/3] Processing: … ===", the command, ffmpeg's lines, "✅ Checked: …"), but is only seen when asked for.
Later changes: `spec/improvements.md` N1, N3, N4, N9 and N18.

### R12. Settings

1. A new first card, **Layout**: "Shelf | Workbench", beside each a drawing of 96 x 60 pt of it, and a line: "Films as pictures. A film opens on a page of its own." and "All films and the tracks of one, side by side."
   A press changes the window behind the panel at once and is remembered at once, whatever is done with the panel. Default: Shelf. The open film, plans, scroll place and a run stay as they are.
2. The Output card keeps "If the file is there: Skip | Add a number"; the folder is in the footer now. The other cards stay.
3. `window` in the config: `layout` ("shelf", "workbench"), place, maximised, last_update_check. Old keys are read past and not written again; `output.folder` stays where it is.
Later changes: `spec/improvements.md` N6, N8 and N10.

---

## 3. Where every old feature went

| 0.1.0 | Now |
| --- | --- |
| Make it play on my TV | The start plan of every film |
| Add / replace / add as default / convert one / only converted ones | Both / Convert, on each track; the star; Remove for the others; "Use for all films" |
| Remove DTS and the like, keep one, remove all subtitles | Remove on each track, "Use for all films" |
| ASS or text to SRT, burn, keep one, extract | ToSrt, Burn, Remove, File |
| Crop: times, timeline, streams, exact | The cut strip on each film; Remove; "Leave the picture out". Any film can be cut, not only the first, and converted in the same run |
| Details card | The film's page, or the right side |
| RESULT, review | The badge and line of each film, its title and body |
| Dry run, Copy Command | "Show the commands": a panel with each film's command, a copy key each and "Copy all". The command line keeps `--dry-run` |
| Console | "Show the log", with "Copy log" |
| Retry, Clear, Open folder | The go key, "Take all films off the list", "Show in folder" |
| Skipped files | "Left out", with the reason, before anything is started |

---

## 4. Facts already proven

Measured on 2026-12-28 with the ffmpeg of `SPEC.md` section 4, on a film with keyframes 10 s apart, a flash and a tone at 14 s, and text from 14 to 15 s. Do not research them again.

1. **Cutting and converting in one run keeps picture, sound and subtitles together** (within one frame), with copied and converted tracks side by side.
2. Fast cut: `-noaccurate_seek -ss <a> -to <b> -i`. Without `-noaccurate_seek` a converted track begins at the wanted time while everything copied begins at the keyframe, so the film starts silent.
3. Exact cut: `-ss <a> -to <b> -i … -ss 0 <out>`, as `exact_crop_command` does. Length 8.03 s for 8 s.
4. Burning text with a cut: the filter needs the film's own time: `setpts=PTS+<a>/TB,<chain>,setpts=PTS-<a>/TB`. Without it wrong text appears or none. Pictures (PGS) need nothing: ran; whether the subtitle is seen is for T25 to look at.
5. Burning one subtitle while others are copied works; so does one source track twice (`copy` and `eac3`) with the star on the second.
6. **Marks**: `-disposition:a:0 0` and `default` wipe "forced", "comment" and the others; `-default` and `+default` leave them, also on converted tracks. 0.1.0 has that bug.
7. Several outputs in one run: `… film.mkv -map 0:s:0 -c:s copy film.eng.0.ass`. A run may also have only such outputs.
8. **A picture**: `-skip_frame nokey -ss <t> -i … -map 0:V:0 -frames:v 1 -vf scale=480:270:force_original_aspect_ratio=increase,crop=480:270,<preview's HDR mapping>,format=rgb24`: 0.08 s in H.264, 0.28 s in 4K HDR10.
   With no keyframe after `t` ffmpeg writes nothing and still ends with 0; then once more without `-skip_frame nokey`, and at last at 0.
9. Reading a film takes 0.05 s.
10. The toolkit's window holds 256 pictures. One of 480 x 270 takes half a megabyte.
11. Phial has patterns for: the card grid (`library/grid.blood`), the menu (`library/view.blood`, `menu`), the fill texture (`library/skin.blood`, `load_fill`, `blood_in`; `library/pictures.blood`, `ASTRAL`), a button that is a vessel (`discord_vessel_button`), the grips (`grip`), and lists drawn only
    where they are in sight (`v.list`). Read only; MIT, keep its notice.

---

## 5. Interfaces

**Types** are in `spec/contract/redesign` and compile: `media_film.blood` becomes `media/film.blood`, `app_types.blood` takes the place of `app/types.blood`. After T24 only the orchestrator changes them.

**Functions.** Names and meaning are fixed; `mut`, `move`, `view` and `needs` are the implementer's.

```
// media/film.blood
tv_plan(probe, tv) -> FilmPlan                         tidy_plan(probe, plan) -> FilmPlan
same_plan(a, b) -> bool                                plan_like(from: Probe, plan: FilmPlan, here: Probe, tv) -> FilmPlan
audio_choices(s: Stream) -> Vec<AudioDo>               sub_choices(s: Stream) -> Vec<SubDo>
film_audio(probe, plan) -> Vec<AudioPlan>              film_subs(probe, plan) -> Vec<SubPlan>
work_of(probe, plan) -> Work
film_outs(path, probe, plan, tv, saving, taken: |str| -> bool) -> Outs      // `taken` covers files and other films
film_check(path, probe, plan, tv, outs, exists, claimed: |str| -> bool) -> Check
film_command(ffmpeg, path, probe, plan, outs) -> Vec<str>
film_seconds(probe, plan) -> Option<f64>               // what the run lasts, for the percentage
expected_film(probe, plan, longer_by) -> Expected      expected_file() -> Expected
// media/words.blood
film_words(probe, plan, tv, check, by_hand) -> Words   film_facts(probe) -> (str, str)     // "HEVC, 4K, HDR10", "18.4 GB, 1:46:12"
track_name(s: Stream, i) -> str                        track_codec(s: Stream) -> str       // "English, signs", "DTS-HD 5.1"
audio_word(s: Stream, what: AudioDo) -> str            sub_word(what: SubDo) -> str        // the Shelf's words
audio_word_new(s, what) -> str                         sub_word_new(what) -> str           // the Workbench's
// media/picture.blood
picture_command(ffmpeg, path, out, video: Stream, at, keyframes_only: bool) -> Vec<str>
// app/state.blood
State.on(mut s, msg) -> Vec<Effect>  needs { std.sys.Fs }
film_of(s, id) -> Option<u64>          order_of(s) -> Vec<u64>           // places in `films`; order_of: as they are shown
shown_film(s) -> Option<u64>           list_says(s) -> str               // a place too. `f` is always a place in `films`, `id` always Film.id
// app/enabled.blood: what can be pressed and what keys say
can_change(s, f) can_convert(s) can_cancel(s) can_use_for_all(s) -> bool
go_key(s) -> Go { label, tip, msg: Option<Msg> }       run_share(s) -> f32     // the go key is off without a msg
open_place(s) -> Option<u64>                           // the film drawn with its tracks: Shelf's open page, Workbench's right side
keyframe_effective(s) -> Option<(f64, f64)>            // R8.3: asked for, really starts; none when there is nothing to say
// app/parts.blood, skin.blood: controls, for any Msg
fill(mut v, key, w, h, radius, image)                  vessel(mut v, key, w, h, share: f32, label, image)
vessel_button(mut v, key, w, label, share, on, image, msg)       // share 1 for a full key
picker(mut v, key, w, label, tone: PickTone, enabled, open: |[f32; 4]| -> Msg)            // Plain, Makes, Gone
menu(mut v, at: [f32; 4], rows: [MenuRow], close: Msg, cursor, mark: |u64| -> Msg)       // cursor is s.menu_row, mark is .MenuRow
MenuRow { key, label, on, danger, line_before, msg }            // draw it in the outermost stack, or it does not cover the window
segments(mut v, key, labels, pick, choose, image, max_w, enabled)
picture_tile(mut v, key, w, h, face: TileFace, fill_image, hot)      // only draws; the card around it has the press, ✕ and menu
timeline(mut v, key, range, width, make: |bool, f64| -> Msg, enabled, image)               // the tube of R8, edge to edge
// app/focus.blood: main gives the focus back after a menu or a panel; a view does nothing for it
TileFace { image, waiting, badge, badge_ink, length, share: Option<f32> }
// app/view.blood                                      // draws the whole window, for both layouts
draw(s, mut v)                         draw_seen(s, mut v) -> Seen
// app/film_parts.blood
tracks_two(s, f, mut v, w)             tracks_table(s, f, mut v, w)       cut_strip(s, f, mut v, w)
// app/film.blood, shelf.blood, workbench.blood, foot.blood, menus.blood, panels.blood
film_page(s, f, mut v, w, h)           shelf(s, mut v, w, h) -> Seen      nothing_yet(s, mut v, w, h)
workbench(s, mut v, w, h) -> Seen      foot(s, mut v, w)                  menu_layer(s, mut v)       panel(s, mut v, w, h)
```

**The command** that `film_command` makes, `n` counting among the outputs of a kind, `i` in the source:

```
ffmpeg [-noaccurate_seek] [-ss a -to b] -i <film>
  -map 0:V -c:v copy                       or the burn's filter and encoder, or the exact cut's encoder; nothing without the picture
  -map_metadata 0 -map_chapters 0
  -map 0:a:<i> -c:a:<n> copy|eac3 [-b:a:<n> … -ac:a:<n> …] -disposition:a:<n> +default|-default [language, title]
  -map 0:s:<i> -c:s:<n> copy|subrip -disposition:s:<n> +default|-default [language, title]
  [-map 0:t? -c:t copy]                    when any subtitle stays (F14)
  [-ss 0]                                  when the picture is encoded and there is a cut
  <film>.tv.mkv
  -map 0:s:<i> -c:s copy|subrip [-f matroska] [-ss 0] <file>          for each saved track
```

**Keys for tests**: `add`, `more`, `settings`, `back`, `update_banner`, `says`; `shelf`, `rail`, `film-<id>`, `film-<id>-off`; `sound-<i>`, `subtitle-<i>`, `sound-star-<i>`, `subtitle-star-<i>`; `cut`, `cut-start`, `cut-end`, `cut-whole`, `cut-fast`, `cut-exact`,
`cut-there`, `cut-quality`; `plan-tv`, `plan-own`; `where`, `all`, `cancel`, `go`; `menu`, `menu-<n>`; `modal`, `layout-shelf`, `layout-workbench`, `commands`, `log`.

**Division of labour** as before: `State.on` alone changes `State`; the view reads it and sends `Msg`; `main` carries out each `Effect`; the worker knows neither.

---

## 6. Measures and looks

In points, from `common.css`; colours by the names of `app/skin.blood`, which has nearly all of them.

| Part | |
| --- | --- |
| Window | 820 x 780 at the start, at least 700 x 650; sides 14; bar 48 as now; footer 32 + 11 above, 13 below |
| Shelf | At least 3 columns; a card at least 200 wide, 16 % of the width from 1250 on, up to 290; gaps 13 across and 16 down; picture 16:9, radius 9, rim `#b0ceff` 18 %; name 13 semibold, line 12 `#93a5c7`; heading 12.5 semibold `#a9b9d6` |
| Badge | 11.5 semibold, radius 5, 7 from the corner, ground `#070c1a` 80 %; gold text and rim when it needs converting |
| Film page | Picture 16:9, a third of the width, 252 to 420; title 17 semibold; tracks in two cards with a gap of 12, rows of 50, pickers 136 x 30 |
| Workbench | Rows of 50 with radius 9, the picked one `#1b2750` → `#142042` with a rim; table rows 43, pickers 162 x 30 |
| Cut strip | Tube 38, radius 8, grips 13 wide in gold; rows of 30 and 16 below |
| Texture | Only in: the go key, the picked segment, running tubes, the kept part of the cut strip. A dark veil under white words (Phial's `blood_under_text`) |

1. Phial's rules hold (`vial/DESIGN.md`): nothing moves by itself, nothing shifts, glow at most 8 pt, gold is for what can be pressed or needs attention.
2. Text that does not fit ends in "…" and has a tip with all of it. Every key that is only a picture has a tip and a name for screen readers. Words on a texture or picture keep a contrast of 4.5 : 1.
3. Wide windows (2560) get more columns, not larger ones; the film's page and Workbench's right side are at most 1100 wide, at the left.
4. No picture yet: dark glass, nothing that spins. A film without one: the same glass with a film sign.
5. Plain words everywhere, as in R5. No emoji in the window; the log keeps its own.

---

## 7. Tasks

Everyone: `SPEC.md` section 6. Each task brings its tests. A view task also adds its pictures to `gallery/main.blood` and `tools/shots.py`, at 700 x 650, 820 x 780 and 1600 x 900, with real frames from samples, and looks at them beside the mockup.

### T24. Make room

**Needs** nothing. **Owns** everything in `app`, `gallery`, `tools/shots.py`, `media/film.blood`, `media/words.blood`, `media/picture.blood`, `media/types.blood` (only `Stream.profile`).
1. The contract types go in. `media/film.blood`, `words.blood` and `picture.blood` get every function of section 5 as a stub that answers something harmless.
2. The old window goes: `pages.blood`, the queue, details, RESULT, review and console of `view.blood`, the pages and run parts of `state.blood`, with their tests. Before a test goes, note what it protects: the report lists **every** test of
   `state_tests`, `audit_tests`, `drawn_tests`, `t20_tests` and `enabled_tests` as moved, gone with its reason, or "for T28", "for T29" and so on. Later tasks work through that list.
3. What stays gets files of its own, with its tests: `settings.blood` (the form, saving, checking, TV formats, updates), `preview_state.blood`, `panels.blood` (Settings, preview, alert).
4. `work.blood` compiles with the new `Ask` and `Event`: gather, read, preview, keyframe and updates work; `Convert` answers `Finished`. Its helpers for starting, writing, checking and names stay for T28.
5. A `view.blood` that puts bar, body by layout, footer, menu, panel, window keys and tip together from stub files with the names of section 5, so that the later tasks never share a file.
- **Accept when** `tools/check.sh` passes, a headless picture shows the bar and the Settings panel over an empty body, and the list of tests is complete.

### T25. The plan (`media`)

**Needs** T24. **Owns** `media/{film,words,picture,probe,text}.blood` and their tests.
1. R1, R2, R3, R5 and section 5's functions. The old builders stay untouched; burning and encoding come from `burn.blood` and `exact.blood`, not from copies.
- **Accept when**
  - for every case of the golden groups `command` and `burn` a plan is written that means the same, and a small parser of both argument lists finds the same tracks, codecs, bit rates, channels, languages, titles and star; the differences allowed are those of R1.2, R1.3, R1.4 and section 4.6, each named in the test;
  - on samples, real runs give what ffprobe should find: each choice for sound and subtitles, Both with the star, a burn beside kept subtitles, three saved files in one run, only files, no picture, fast and exact cut with a conversion, a cut with a text and with a PGS burn (seen in a
    picture at the right time), marks kept, 10 bit HDR10, a cover and a font;
  - R3 is tested with films whose tracks differ in number, order, language and codec; R5 with every row of its table;
  - picture commands work for SDR, HDR10, a 3 s film with one keyframe, and a time past the end.

### T26. The controls (`app/parts.blood`, `app/skin.blood`)

**Needs** T24. **Owns** `app/{parts,skin,timeline,tips}.blood`, `app/fill_data.blood`, `tools/fill.py`, their tests, and the page `main` of the gallery.
1. `fill`, `vessel`, `vessel_button`, `picker`, `menu`, `segments`, `picture_tile`, the grips, and the timeline as R8's tube. Phial's `ASTRAL` as bytes in `fill_data.blood`; without the picture the gradient of now.
2. Every control: pointed at, pressed, focused, off; reachable by Tab, pressed by Space and Enter; the menu by arrows, stays in the window at each corner.
- **Accept when** each is on a gallery page in every state at 1x and 2x, and tests press each by mouse and keyboard.

### T27. The program around it (`app/main.blood`)

**Needs** T24. **Owns** `app/{main,memory,config}.blood` and their tests.
1. Two workers (R4.2): `Tell` goes to the one for its `Ask`, `Kill` and `KillLook` end the right one, both are heard, both end when the window closes, and ffmpeg of both with them.
2. `LoadFilmPicture`, `ReleaseImage`, `FillPicture` at the start. Never more than 100 film pictures; freed when a film leaves the list and when it is far out of sight.
3. `Saw` goes to the state after a whole draw, only when it changed. The mouse's back button sends `Back`.
4. R12.3, and `SaveWindow` at once.
- **Accept when** tests show each, also: a config of 0.1.0 is read with everything it still means; 300 pictures come and go without the number growing; the start takes no longer than 0.1.0's (0.3 to 0.4 s).

### T28. The worker (`app/work.blood`)

**Needs** T25. **Owns** `app/{work,run,gather,look}.blood` and their tests.
1. `Convert` by R11, `Picture` by section 4.8, `Read`, `Keyframe` by film id. Free space for all outputs, folder problems, names taken meanwhile, D18 for every file of a film, mastering data after a burn or an exact cut, checking the film and each saved file, `Wrote`.
2. The old `run_one` and `run_crop` with their tabs go, and `golden transcript` with them; what R2 of `SPEC.md` meant is tested by the lines of R11.6.
- **Accept when** tests with stand-ins show: a run of three with a failure in the middle; cancel at each step; a film changed since; a full drive; two films with one name; numbers. And real runs on samples do the first two, and a film with a film and two files as outputs, all checked by ffprobe.

### T29. The state (`app/state.blood`)

**Needs** T25. **Owns** `app/{state,enabled}.blood` and their tests.
1. R4, R3's "Use for all films", R8's fields and grips, R9's menus, R10's words, R11's stages, R12.1. Works through T24's list for this task.
2. After each change the films it touched get new `outs`, `check`, `words` and `group`; whether a file exists is only asked for names that changed.
3. Film pictures: `PictureIs` gives `LoadFilmPicture` when the film still wants it, else `DropFile`; `FilmPictureIs` puts the picture in and gives `ReleaseImage` for the one before; an image of none
   and `NoPicture` set `never`. `main` keeps at most 100 and says `FilmPictureGone` for one it freed (done). `Saw` asks for what came into sight.
- **Accept when** each numbered point has a test, every `Event` in every `Busy` and `Modal` leaves a known state, no order of answers makes `looking` stick, and with 2000 films a changed track is done within 20 ms and dropping them never blocks for more than 50 ms.

### T30. One film (`app/film.blood`, `app/film_parts.blood`)

**Needs** T26, T29. **Owns** these two and their tests. R6.3, R7.2's table, R8.
- **Accept when** the pictures match `shelf-film.png` in order and measures; a film with 8 sound and 30 subtitle tracks, long titles in Japanese, no length, no picture, only a picture; nothing moves while a grip is dragged or a cut begins (tested by the places of all keys).

### T31. Shelf (`app/shelf.blood`)

**Needs** T26, T29. **Owns** it and its tests. R6.1, R6.2, R6.4, R11.2.
- **Accept when** the pictures match the three others; 0, 1, 5 and 2000 films, with a frame of 2000 drawn in 8 ms at most; every stage; 700 and 2560 wide; keyboard alone can open, take off and scroll.

### T32. Workbench (`app/workbench.blood`)

**Needs** T26, T29; uses T30's `tracks_table` and `cut_strip` through the stubs until those are merged. **Owns** it and its tests. R7, R11.2.
- **Accept when** the pictures match `workbench.png` with the additions of R7.2 and a run; the same films and stages as T31.

### T33. Bar, footer, menus, panels

**Needs** T26, T29. **Owns** `app/{top,foot,menus,panels,updates_ui}.blood`, `win/top.blood` if the bar's free place needs it, and their tests. R9, R10, R12.1, R12.2, the panels Commands and Log.
- **Accept when** all menus are shown at each edge of the window, the go key in each state, both Layout drawings, commands of three films copied by `as_copied`; the bar still drags, double-clicks and opens its menu where it is free; long folder names; 700 wide with an update on offer.

### T34. The old ways go

**Needs** T28 to T33. **Owns** `media` (all), `tools/{golden,check}`, golden data, `AGENTS.md`, `README.md`.
1. What only the old window used goes: `settled`, `Tab`, `Page`, `Options`, `check_job`, `result_lines`, `outputs`, the builders the command line does not use, and their golden groups. Before a function goes, its case is held by T25's test or by the command line's.
2. `AGENTS.md` describes the new layout of files and drops what no longer exists. `README.md` gets new words and pictures.
- **Accept when** no function of `media` is unused (looked for by name), `mkvtoolkit audio` and `crop` give the same as 0.1.0 on all samples, and `tools/check.sh` passes from a fresh clone.

### T35. Audit, and the screen

By the orchestrator, on the owner's screen, as T11b was.
1. Every number of R1 to R12, and every row of section 3, tried for real in both layouts. Films compared with 0.1.0's for the same choice.
2. Mouse, keyboard alone, 100 and 150 %, both screens, 700 x 650, maximised, during a run. The layout changed during a run.
3. The owner tries both layouts before anything is released. Then `APP_VERSION` 0.2.0, an update from 0.1.0 for real, and the release, **only with the owner's word**, also for the GitHub login.

---

## 8. Order, and how to delegate

| Wave | At the same time | Before the next wave |
| --- | --- | --- |
| 1 | T24 | Merged; the orchestrator reads the list of tests |
| 2 | T25, T26, T27 | Merged; the orchestrator runs T25's commands on samples of its own |
| 3 | T28, T29 | Merged; a run through state and worker without a window |
| 4 | T30, T31, T32, T33 | Merged one by one, T30 first; look at all pictures beside the mockups |
| 5 | T34 | Merged |
| 6 | T35 | The owner's word |

All of it happens on the branch `redesign`; each task has a worktree and a branch `t<number>` from it. `main` stays at 0.1.x, so a repair can still be released, until T35 is done. The orchestrator merges and is the only one to change the contract types and this file.

**Text to give a subagent**

> You do task **T_n_** of `spec/redesign.md` in your checkout of the `mkvtoolkit` repository. Read `spec/redesign.md` first, all of it, then sections 1, 4 and 6 of `SPEC.md`, and the mockup your task names. The old window is at
> `git show v0.1.0:<file>`. Change only the files your task owns. You are done when every item under "Accept when" holds and you have run what shows it. Do the work yourself, without subagents. End with the report described in rule 10. Commit on your branch, without a
> co-author; do not push.
