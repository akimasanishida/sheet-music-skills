---
name: score-to-midi
description: Convert a sheet-music PDF (vector-engraved or scanned) into an accurate MIDI file with the bundled scoremidi toolkit — image analysis for pitches, zoomed visual reading for rhythm, automatic cross-verification until 0 problems. Use for requests like "楽譜を MIDI に", "この PDF の楽譜を MIDI にして", "score PDF to MIDI", transcribing pages of a piano, chamber or orchestral score. Never use OMR engines (Audiveris, oemer, ...).
---

# Score PDF → MIDI (hybrid workflow)

This file is a set of instructions; the reading itself is done by the Python package `scoremidi/` in the same folder, run with uv.
`SKILL` = this folder: `${CLAUDE_SKILL_DIR}` (if that is not filled in, the folder this file was read from).
Commands below are shortened to `uv run scoremidi ...`. Unless the current directory is SKILL, write
`uv run --project "$SKILL" scoremidi ...`, and for the scripts `uv run --project "$SKILL" python "$SKILL/scripts/<x>.py"`.
A score lives in `scores/<name>/` below the user's current directory. Do not put scores into SKILL: an installed plugin
folder is replaced by the next version. Reference files:
- `NOTATION.md` — transcription text format (tokens, voices, tuplets, grace notes, ties, directives)
- `LESSONS.md` — pitfalls found on real scores; read before the first transcription of a session
- `SUBAGENT_PROMPT.md` — the per-page worker prompt for big scores (template)

**Rule zero: no OMR engines.** Their accuracy was tested and rejected. Pitches come from geometry,
rhythm from reading, and `verify` is the referee.

## 1. Set up
```
uv run scoremidi classify <pdf> --pages 1-3        # vector (glyphs) or raster (scan) per page
uv run scoremidi init <name> <pdf> --pages 1-3 --parts RH:0,LH:1
```
Edit `scores/<name>/score.yaml`:
- `parts`: one entry per part: `staff` (index inside a system, 0 = top), `program`, `channel`,
  `transpose` (written→sounding semitones) and `transpose_diatonic` (steps), `vel_offset`, `legato`, `track`.
  Give every part its own `channel`: on a shared one a unison cuts the longer note short (voice doubled by the piano).
- `default_clefs` (per staff index) and `clefs` changes `{page, system, staff, x, clef}` — they persist forward.
  Orchestral scores whose pages omit staves: give each part its own `clef` and write changes as
  `{page, system, part, x, clef}` — they then follow the part through `staff_maps`.
- `ottava` ranges `{page, system, staff, x0, x1, octaves}` (8va = 1, 8vb = -1).
- `staves_per_system` when systems are not detected correctly (orchestral scores: set it, unless the
  staff count changes from page to page — then leave it out and check the automatic grouping).
- `skip_sp`: clef/key zone after a system start, in spaces (`{default: 5.5, p1: 8.5}` per page).
- `dense`: small-spacing detector mode (auto when staff spacing < 28 px); see LESSONS.md.
- `bars` overrides per system: `p<page>s<system>: {add: [x...], remove: [x...]}`.
- Vector PDFs: standard (SMuFL) music fonts, as in MuseScore PDFs, are recognised without configuration. Otherwise
  `fontmap` (see `scoremidi/vector/fontmaps/`); unknown font → `uv run scoremidi glyphsheet <pdf> --page N`,
  identify noteheads/accidentals in the contact sheet, write a new map JSON.
  Keys are character ids as pdfminer reports them (CID, or the character code in simple fonts).

## 2. Analyze and inspect
```
uv run scoremidi analyze scores/<name>/score.yaml [--pages 3-5]
```
`--pages` re-analyzes only those pages (the others must exist); the summary prints every page's
measure range (`p3: m15-m22 (8 bars; ...)`).
Output in `scores/<name>/work/`: `p<N>/{staves,systems,heads,symbols,meta}.json`,
`measures_detected.txt` (detected pitches per measure/staff, `?` = uncertain position, `(o)` = hollow),
`overlays/p<N>_s<S>_m<a>-<b>.png` (heads circled + pitch labels, measure numbers).
Check in the overlays: staves found, every barline present (add/remove overrides), clef changes
(labels jump by a sixth/third when a clef is wrong), 8va ranges. Re-run `analyze` after edits.
**First count the measures of every system on the page image** and compare with the overlay
labels — repeat signs and long chord stems create false barlines, faint barlines are missed, and a
single error shifts every later measure number (LESSONS.md, Geometry).
Clef changes: every mid-system clef must be in `clefs` (the clef at a system start only repeats the
current one and needs no entry).

## 3. Transcribe (visual reading)
For each measure read rhythm, rests, dots, ties, slurs, tuplets, grace notes, accidentals, ornaments,
dynamics from `overlays/` and zooms:
```
uv run scoremidi zoom scores/<name>/score.yaml --measure 15 [--to 16] [--staff 0] --scale 1.5
uv run scoremidi zoom scores/<name>/score.yaml --page 1 --box x0,y0,x1,y1 --scale 2
uv run scoremidi heads scores/<name>/score.yaml --measure 15
```
Take pitches from the detection listing (it is more precise than eyes); write **sounding** pitches
with accidentals applied (accidentals carry to the end of the bar, same staff position/octave).
Format: `NOTATION.md`. Write measures into `transcription*.txt` (several files are fine).

## 4. Verify until 0 problems
```
uv run scoremidi verify scores/<name>/score.yaml [--measures 10-20 | --pages 3] [-v]
```
Checks: every voice fills its bar; per staff, the written pitch sequence (all voices merged by onset,
8va and transposition applied) equals the detected filled heads (and hollow heads for vector PDFs);
equal onsets are vertically aligned across staves and x increases with onset (catches rhythm errors).
On a mismatch: zoom, decide by pixels, fix either the transcription or the score.yaml
(clef/8va/bars). If detection itself is wrong (smudge, beam fragment, clef blob), mark the token with
the `x` flag and note why in a comment. Do not hand-wave a mismatch away.

Merging drafts from other sources (other agents, older formats): convert to this format exactly —
numeric `dyn`, `repeat_start`/`repeat_end`, no `clef`/`key` lines, grace notes with their printed DUR —
and treat their pitches as unverified until `verify` passes.

Hollow heads (half/whole) are not compared on scans by default (holes are often broken in scans):
check each one with `zoom` against the staff lines.

## 5. Output and back-check
```
uv run scoremidi midi scores/<name>/score.yaml [--measures 1-14]   # out/<out_name>.mid
uv run scoremidi render scores/<name>/score.yaml    # MuseScore re-engraving (png/pdf) in out/
```
For a DAW (Cubase): `uv run scoremidi players <score.yaml> --out <Name>_Cubase.mid [--tremolo hold]` writes one track per
player; a unison (`a 2`) sounds from both players' tracks. Needs `players:` in score.yaml and the `players` directives (NOTATION.md).
Each track also gets the `dyn` curve as CC1 (sampler long notes ignore velocity; `--no-cc` leaves it out). Velocities stay:
short notes and percussion use them.
`--keyswitch` adds articulation keyswitches (`players.keyswitch`: notes under `below` seconds -> short articulation), for
samplers whose long patch speaks too slowly for fast notes.
`--layer` writes only those parts, as a long track plus a second track with the fast notes in the short articulation
(better for detached eighths, where switching alone makes the notes too short).
Deliverables, unless the user wants them elsewhere: the MIDI as `<Name>.mid` in the working directory; the re-engraved score as
`rendered/<Name>.pdf`, and its page images (PNG) in a per-piece subdirectory `rendered/<Name>/`
(no loose PNGs directly in `rendered/`).
Compare the rendering with the source page by eye (enharmonic spelling, tie display and clef choices
of MuseScore differ; notes must not).

## 6. Big scores: parent + one subagent per page
Context is the bottleneck. The parent:
1. runs `classify`, writes `score.yaml` (parts with per-part clefs, transpositions, `staff_maps` for
   pages that omit staves), runs `analyze` once for all pages, fixes systems/bars globally;
2. writes the page table (`analyze` prints it; keep it as `measures_per_page.md`) and checks every
   page's bar count against the print;
3. (Sonnet 5.6 is accurate enough and about 1/3 of the Opus cost; headless resumable workers: `$SKILL/scripts/run_pages.sh <score.yaml> <parallel> <page>...`)
   dispatches **one subagent per page** with the prompt in `SUBAGENT_PROMPT.md` (fill the `{...}`);
   pages are independent and can run in parallel;
4. each worker writes only `pages/p<NN>.txt` (score.yaml: `transcription: [pages/p*.txt]`) and reports
   proposed score.yaml fixes (clefs/bars/8va/staff maps) — the parent applies them and re-runs
   `analyze --pages N`;
5. runs full `verify`, on scans `scripts/recheck_long.py` and `scripts/recheck_accidentals.py` (LESSONS.md), `scripts/page_ties.py` for ties across page breaks (look at them with `scripts/tie_sheet.py`), compares the `way`s reported as still in force with the next page (a worker sees only its own page; end or repeat them where needed), then `midi`, `render`, spot-checks the rendering.

### Dense orchestral pages (20+ staves, spacing ~20 px) — worker procedure
- **Never read a whole page**: at 22 staves it is unreadable. Work per instrument group and measure
  range: `uv run scoremidi zoom <yaml> --measure N --to N+2 --staff S --scale 2.5`, or a group box
  (`--page P --box x0,y0,x1,y1 --scale 2`) of 3–4 staves (woodwinds / horns+trumpets / trombones+tuba /
  percussion / strings).
- Take the pitch skeleton from `measures_detected.txt` (one line per measure × staff index), read
  rhythm/rests/ties from the zooms, write sounding pitches (transposing parts!).
- **Doublings are the cross-check**: Ob/Cl/Vn, Fg/Vc/Cb (Cb an octave lower in sound), Pos3/Tuba,
  horns in pairs. When two staves that should agree differ, zoom both before deciding.
- Common detector traps (decide by pixels, then fix the text or use `x` / `ignore` with a reason):
  a head fused with the end of a tie/slur arc (missed), a filled head with a white streak (seen as
  hollow), beams of small grace notes (seen as a head), hollow chords of a third (holes tiny — check
  them by zoom; hollow heads are not compared on scans).
- Clef changes inside a staff (Va treble/alto, Vc tenor/bass, Fg tenor/bass) must be in score.yaml at
  the x between the last old-clef note and the first new one; a whole run off by a sixth/third = missing clef.
- **Multiple systems on one page** (Meistersinger p14: two reduced systems): measures continue from
  the first system into the second; each system has its own staff map (`p14s0`, `p14s1`).

## Transposing and orchestral scores
- Transcription holds **sounding** pitches; `transpose`/`transpose_diatonic` in `parts` map written→sounding
  (Horn in F: −7/−4, Horn in E♭: −9/−5, Clarinet in B♭: −2/−1, Clarinet in A: −3/−2, Trumpet in D: +2/+1,
  Piccolo: +12/+7, Double bass / contrabassoon / guitar: −12/−7). Verify converts back to written.
- Orchestral systems: set `staves_per_system` (or check that systems were grouped right), and map every
  staff index to a part. Two instruments on one staff (e.g. `Fl 1.2`): use voices of one part or two parts
  with the same `staff`. Empty staves of instruments with rests may be omitted from the print (condensed
  systems): then the staff index→part mapping changes per system — declare it in score.yaml:
  `staff_maps: {p3s1: {Fl: 0, Ob: 1, Hn: null, Vn1: 2}}` (`null` = part not printed in that system;
  its notes are then not compared, so check them by eye).
- Percussion: channel 9; use `clef: perc` and write the pitch that the drum map needs.
