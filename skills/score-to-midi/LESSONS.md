# Lessons from real scores (read before transcribing)

## Geometry
- **Scans are skewed and curved.** Staff lines are tracked strip by strip and fitted with a cubic; on the
  K.545 scan the lower systems tilt by up to 0.8 staff space. Never assume straight lines.
- **Ledger-line notes drift.** Extrapolating the fitted lines put notes above the staff ~0.3 position
  too high, and an oversized/smudged head can drift more. The detector now re-measures heads outside the
  staff against the *local* ledger line (through it → on it; touching → one step beyond). If a ledger
  note is still `?`, zoom and count ledger lines.
- **Touching heads merge.** A third printed as stacked heads becomes one tall blob; it is split into
  two (or three) heads by height. A whole-note third looks like an "8" (K.545 m9 LH: F3+A3).
- **Clef / key / time-signature zone.** Clef balls and time-signature digits look like heads; the zone
  after the first barline of each system is skipped (`skip_sp`, default 4.8 spaces on scans).
- **Mid-line clef changes.** Put the `x` of a clef change *after* the last note of the old clef. A clef
  at the end of a line (courtesy clef) placed too early re-reads the last note (K.545 m17: D4 read as B5).
- **Faint or slanted barlines** can be missed (K.545 system 6): add them with a `bars` override; check
  every system's measure count in the overlays.
- **Hollow heads on scans** often have broken outlines, so hole filling misses them; verify each half/
  whole note by zooming against the staff lines.
- **Staff-line fit can be off by a quarter space.** K.545 p3 bottom staff: line 5 was tracked 10 px
  (0.24 sp) too high over the whole staff, so a chord's G2 on that line read F2. The line repair now
  uses each staff's own spacing and a 0.2 sp tolerance. If a note on/near an outer line reads one step
  off and is not `?`, print the fitted line y against the ink rows of that column before blaming the
  print (`staves.json` holds the cubic per line).
- **Spurious and missing barlines** (K.545 pp. 2–3, 7 of 14 systems): a repeat-start barline at the
  beginning of a system is counted as a measure; long chord stems spanning both staves (LH chord stem
  up + RH chord stem down at the same x) are taken for barlines while a faint real barline is missed.
  Before transcribing, count the measures of every system in the page image and compare with the
  overlay labels; measure real barline x by the column ink between the top line of the top staff and
  the bottom line of the bottom staff, then `bars: p<P>s<S>: {add: [...], remove: [...]}`.
- **Clef-change x**: take it from the overlays — clef glyphs often show up as a `?(o)` head in
  `measures_detected.txt` (e.g. `G3@4308(o)`); the clef x must lie between the last note of the old
  clef and the first note of the new one. A wrong x shows as a whole chord off by a sixth/third.
- **Small heads**: grace notes are not compared; filled heads with a broken outline (scan) or touching a
  beam/another head are sometimes missed — confirm by zoom, then split/`x` with a reason.
- **Beam fragments, slurs, dynamics** (`f`) occasionally pass the head filter — the verify mismatch shows
  an extra group; zoom, then use `x` only if the printed note really is not there.

## Dense orchestral scans (Meistersinger, 22 staves, 19 px spacing)
- **Barlines slant differently across the page** (13 px drift at the first barline, 32 px at the last
  over 22 staves): bars are found per barline with their own skew; head x is corrected for it (`xd`,
  the x printed in `measures_detected.txt` and verify). score.yaml x values use that frame.
- **Stacked 4/4 digits** pass the full-column test; they are rejected as too wide (run width).
- **Courtesy key signature after the final barline** extends the staff lines: not a bar (p14, p18).
- **Thick ledger lines fuse with heads** (tuba B1/A1 read as nothing): dense mode erases ledger runs
  >= 1.4 sp and trims thin spurs off head cores.
- **Hollow heads have thick outlines**: their core passes as a filled head; the enclosed hole decides
  (hole >= 0.05 sp², >= 0.3 sp wide, wider than tall — the white speck where a stem meets a filled head
  is narrow). A filled head with a printed white streak then reads hollow (p1 m7 Cb): `x` it.
- **Sharps/naturals**: their crossbars give two head-sized cores; two vertical strokes 0.3–0.85 sp
  apart mark them as accidentals. Flats are rarely mistaken.
- **Seconds** in chords (heads on both sides of the stem, ~1 sp apart) are merged by verify.
- **Small grace-note beams** read as a head (p2 m13 timpani): `ignore staff14@3338`.
- **Pages omit and split staves** (no harp; 1te/2te Fl/Ob/Cl; 3 horn staves; horns in E): one part per
  printed staff, `staff_maps` per page, part-based clefs, page-start clef entries for Fg/Va/Vc.
- Hollow heads are still not compared on these scans (with `verify_hollow: true` p1-2 gave 72 false
  problems): after verify run `scripts/recheck_long.py` (template search; 1513 of 1612 long notes confirmed, 13 doubtful, 7 of them wrong).
- **verify 0 does not mean the notes are right**: it knows nothing of accidentals and, on scans, of long notes. In the Meistersinger 26 bars
  were wrong after 0 problems (a listener heard one chord). Run `scripts/recheck_accidentals.py` too: typical faults were a sharp not carried to
  the end of the bar, the clarinets' key signature forgotten, a sign given to the wrong head of a chord. A natural printed in the NEXT bar
  proves that the note before it was altered (m35, m36, m195).

## Reading
- **Accidentals carry to the end of the bar** at the same staff position and octave (K.545 m9: C#5 twice,
  m19: F#5/F#4 carried). Courtesy naturals change nothing. Write sounding pitches.
- **8va brackets**: the transcription is sounding pitch; give the bracket x-range in score.yaml so
  verify maps the printed position correctly. "(8va)" at a line start continues the bracket.
- **Surprising readings must be measured, not "corrected"**: K.545 m15/17 reads G5(tr)·F#5 | F#5 — two
  equal heads on the top line; it is a 4–3 suspension, correct as printed. Equally, never change a note
  to fit an expected pattern (Op.10-1 m4 really ends D4 C4 A3 C3).
- **Ties vs slurs**: an arc between two adjacent heads of the same pitch is a tie (K.545 m23 A5·⁀A5).
  An arc that starts on another pitch is a slur even if it ends over a repeated note: K.545 m60/62
  `C5:3/4:tr B4:1/4 B4:1` — the arc joins C5 to the 16th B4, the quarter B4 is struck again (like m15).
- **Accidental carry-over decides unmarked notes**: K.545 m36 LH beat 4 `G#3` has no sign, the `#` on
  beat 1 at the same position carries; a printed natural (m31 RH F5, m36 LH F3) is courtesy only when
  nothing earlier in the bar altered that position — still write what sounds.
- **Hollow chords**: count the heads against the lines in pixels; K.545 m41 LH second chord is
  C3+G3+Bb3 (E3 space empty), m54 LH whole F3+A3 prints like an "8".
- **Rhythm is verified by alignment**: simultaneous notes are engraved vertically aligned; if verify
  reports "x does not increase" or "misaligned", the durations before that point are wrong.
- **Cross-staff passages** (Op.10-1 arpeggios): the part is the hand, but each note is compared on the
  staff where it is printed — use `s<N>` or split into the part whose staff it is printed on.

## MIDI
- **Re-strike of a sounding pitch** (Op.10-1: held C3 octave + arpeggio C3) used to cut the long note
  short at the next note-off; the generator now ends the earlier note just before the re-strike.
- Trills are expanded as 32nds from the upper diatonic neighbour; staccato = 50 %, legato default 95 %.
- `verify` does not see a trill's upper note. In a key with sharps or flats list all `:tr` tokens without `u` and compare the
  neighbour with the key signature (six wrong ones survived in Meistersinger m113-115, A major: B4 needs `uC#5`).
- A turn over a note: three `g` tokens before it (`Eb5:1/8:g D5:1/8:g C5:1/8:g D5:.75`); `verify` does not compare them.
- Trill endings printed as small notes are trailing grace notes: they shorten the trill, not the next
  bar (`D5:4:tr C5:1/4:g D5:1/4:g`, K.545 m70).
- Repeats: `repeat_start`/`repeat_end` + `expand_repeats: true`; check the MIDI length:
  K.545 (28 + 45 bars, both repeated) = 146 bars = 265 s at ♩=132.
- Tempo: when the score only says "Allegro", choose a tempo and say so in the report.

## Process
- Pitches from geometry, rhythm from reading, **verify must report `problems: 0`**, then back-render
  with MuseScore and compare by eye. Report which readings were uncertain and how they were decided.
- Keep context small: work page by page, read overlays rather than whole pages, use subagents for
  pages (see SKILL.md §6).

## Typical misreadings (52 differences judged against the print, 2026-12)
- **Ties are the most missed item**: small arcs under a slur (B5~B5 inside a long slur), and arcs that run to the page edge.
  For the last bar of a page look at the first bar of the next page (`zoom --measure N+1`), and flag `~` there.
- **Tremolo strokes** on stems and under whole notes (strings, last pages) -> `trem`; never a plain held note.
- **Closing notes of trills** (two small notes) after every single trill, not only the last -> `g` tokens.
- **Dotted 8th + 16th is .75 + .25.** Never turn it into a triplet to satisfy the alignment check; use `x` with a reason.
- **Hollow heads are not compared by verify**: read every half/whole chord against the staff lines (thirds vs seconds,
  ledger lines) and compare it with the tied bar next to it.
- Cb sounds an octave below the written note, also in single whole notes.
