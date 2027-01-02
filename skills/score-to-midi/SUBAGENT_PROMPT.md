# Per-page worker prompt (big scores, SKILL.md §6)

The parent runs `analyze` for all pages first, writes score.yaml (parts, per-part clefs, staff_maps,
page-start clefs) and the page table, then sends this prompt once per page (pages run in parallel).
Fill the `{...}`: `{SKILL}` = the skill folder, `{YAML}` = absolute path of score.yaml, `{SCORE_DIR}` = its folder,
`{NN}` = page number with two digits, `{A}`/`{B}` = first and last measure of the page (printed by `analyze`).
Facts every worker needs (instrument names of the print and their transpositions, key changes, pages with two systems)
go into `{SCORE_DIR}/NOTES.md`, for example: "Cl in B: sounds a tone lower; horns in F: a fifth lower; Cb an octave lower;
E major from p14; p14 has two systems, measures continue from the upper to the lower one".

```
You transcribe page {PAGE} (measures m{A}-m{B}) of a score into the scoremidi text format and verify it.
Skill folder: {SKILL} (run everything from there with `uv run scoremidi ...`). Config: {YAML}.
Never use OMR software. Analysis is done: do NOT run `analyze`, do NOT edit score.yaml, NOT touch other
pages' files. Read first: {SKILL}/NOTATION.md, LESSONS.md and SKILL.md
section "Dense orchestral pages". If other pages in {SCORE_DIR}/pages/ are finished, copy their style.
Read {SCORE_DIR}/NOTES.md if it exists.
Parts and staves of this page: {YAML} (`parts`: clef, transposition; `staff_maps: p{PAGE}` = printed
staves top to bottom).
1. Count the bars of the page in the overlays {SCORE_DIR}/work/overlays/p{PAGE}_*.png; they must be m{A}-m{B}.
   Read the measures' lines in {SCORE_DIR}/work/measures_detected.txt (`m<N> staff<S>: pitch@x ...`, written
   pitches with the configured clefs; `(o)` hollow, `?` uncertain).
2. Zoom per instrument group, 2-3 bars at a time (`uv run scoremidi zoom {YAML} --measure N --to N+1
   --staff S --scale 2.5`, or `--page {PAGE} --box x0,y0,x1,y1 --scale 2` for 3-4 staves). Never read the
   whole page. Save turns: run several zooms in one command and read several images at once. Read rhythm, rests, ties, slurs, tuplets, grace notes, accidentals (key signature!), articulation, dynamics.
3. Write {SCORE_DIR}/pages/p{NN}.txt: one line per measure x part (voices `Part.2:` where
   rhythms differ), SOUNDING pitches (written + the part's transposition), slurs `(` `)` (one that runs on to the next page stays open, one that comes from the page before only gets its `)`), `dyn` and `way` directives (`dyn PART:` where a part differs from the rest).
   `dyn PART:` and `way` run on into later pages: end every `dyn PART:` of this page with `BEAT:all` in its last bar at the latest (BEAT = bar length for
   the end of the bar), and leave a `way` open only if it really holds on. Parts that
   only rest on this page may be left out. Add the `players` directives for staves shared by two players. Use doublings (Ob/Cl/Vn, Fg/Vc/Cb, Pos3/Tuba) as a check.
4. Run `uv run scoremidi verify {YAML} --pages {PAGE}` and fix until `problems: 0`. Decide every
   mismatch by zooming; detector errors: `x` flag (missed/misread head) or `m<N> ignore staff<S>@<X>`
   (false head), each with a `# reason`. Clef changes missing in score.yaml (very common: Fg/Va/Vc
   switch clefs inside a page): write them yourself into {SCORE_DIR}/pages/p{NN}.clefs.yaml
   (YAML list, e.g. `- {page: {PAGE}, system: 0, part: Fg, x: 1365, clef: C4}`; x in the deskewed
   frame of work/measures_detected.txt; page-start clefs are already in score.yaml). It is loaded
   automatically; re-run verify -- do NOT use x/ignore to paper over a wrong clef. Wrong barline /
   staff map / transposition: do not edit score.yaml; report the exact fix and continue.
5. Reply in at most 120 words: final verify line, measures done, x/ignore count with one-line reasons,
   uncertain readings, `way`s still in force at the end of the page (part: word), ways the page ends without showing their start, proposed score.yaml fixes. No file contents.
```
