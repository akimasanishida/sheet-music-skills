# Transcription text format (`scores/<name>/transcription*.txt`)

One line per measure × part/voice, plus directives. `#` after whitespace (or at line start) starts a
comment — `C#5` is a pitch, `C5 # note` is a comment.

```
tempo 132                       # global default (score.yaml `tempo` if absent)
time 4/4                        # global default
m1 dyn 58                       # velocity from m1 on (steady)
m9 dyn 64->96                   # crescendo from m9 to the measure of the next dyn directive
m1 RH: C5:2 E5:1 G5:1           # part RH (voice 1 implied)
m1 LH.1: C2+C3:4                # part LH voice 1
m1 LH.2: r:1/4 C3:1/4 G3:1/4 C4:1/4 r:3
m1 pedal 0:down 15/4:up         # sustain pedal at beat offsets (quarters) inside the bar
m5 time 3/4                     # time signature from m5 on
m20 tempo 120
m1 repeat_start                 # with score.yaml expand_repeats: true the section is played twice
m8 repeat_end                   # (a repeat_end without a preceding repeat_start goes back to the first measure)
m9 repeat_start                 # next section, e.g. K.545: m28 repeat_end, m29 repeat_start, m73 repeat_end
m9 dyn Vn1: 0:56 2:64->96       # dynamics of one part, at beats (see below)
m9 way Vn1: 0:pizz 2:arco       # how one part plays from there on (see below)
m60 players Hn12: 0:a2 2:1      # shared staff: from beat 0 both players in unison, from beat 2 only player 1
m13 ignore staff14@3338         # detected "head" that is no note (beam blob, smudge): staffN@X as printed by verify
```

## Tokens
`PITCH[+PITCH...]:DUR[:flag[:flag...]]` or `r:DUR`

- **PITCH**: sounding pitch, letter + accidental + octave: `C4` (middle C), `F#5`, `Bb3`, `C##4`, `Ebb5`.
  Accidentals are always written out (key signature, carry-over within the bar, courtesy) — the token
  is the actual sound. Transposing instruments: write the **sounding** pitch.
  A `~` right after a pitch ties only that pitch of a chord (partial tie): `A3~+G4:1` then
  `A3+F#4:1` in the next bar holds A3 and re-strikes nothing else.
- **DUR**: in quarter notes. Decimal or fraction: `1`, `.5`, `1.5`, `3/4`, `1/3` (triplet eighth),
  `1/6` (sextuplet sixteenth), `1/8` (32nd). A chord is one token: `C4+E4+G4:1`.
- Each voice must add up exactly to the bar length; pad with rests. **Grace notes (`g`) are never
  counted** in the bar length, whatever DUR they carry.
- Directives are only those shown above (`tempo`, `time`, `dyn`, `way`, `pedal`, `players`, `repeat_start`,
  `repeat_end`, `ignore`). `dyn` takes MIDI velocities, not letters: use roughly pp 40, p 56, mp 64, mf 76,
  f 96, ff 110; cresc./dim. = a ramp `a->b` up to the next `dyn`. There is no `clef`/`key` directive:
  clefs live in score.yaml, the key signature is applied by writing accidentals into every pitch.

## Flags
| flag | meaning |
|------|---------|
| `tr` | trill starting on the upper diatonic neighbour, 32nd-note alternation (write the trill out if the neighbour needs an accidental) |
| `u<PITCH>` | with `tr`: the sounding upper note when it is not the natural one (key signature or accidental!): `G5:4:tr:uAb5`. Never write trills out in 32nds |
| `trem` | unmeasured tremolo (3+ stem strokes) or drum roll: `C4+E4:4:trem`. Never write it out in 32nds. One or two strokes are measured repeats (8ths / 16ths): write those notes |
| `trl` | trill starting on the main note |
| `st` | staccato (50 % length) |
| `ten` | full length |
| `acc` | accent (+18 velocity) |
| `(` `)` | first and last note of a slur: `C5:1:( D5:.5 E5:.5:)`. Every note from `(` up to the one before `)` is joined to the next one. May cross barlines, also into another voice of the part when the next bar is split differently (`m1 RH.2: … D4:1:(` then `m2 RH: E4:4:)`; a chord with `(` may end as `)` in both voices). One printed slur over two voices: mark both; one note can end a slur and begin the next (`E5:1:):(`). A rest inside a slur, a missing `)` or a second `(` is reported (not when the slur comes from or runs to a page that is not transcribed yet). A tie is no slur: write `~`; a slur over tied notes has both |
| `stst` | staccatissimo, wedge (30 % length) |
| `marc` `sf` `fp` | marcato (^), sforzando (sf, sfz, fz), fortepiano: in the MIDI like `acc`; kept apart for programs that play them differently |
| `~` | tie into the next note of the same pitch in the same part (also across barlines; chain allowed; the next note must start where the tied one ends — a dangling tie never swallows a later note). On a chord the flag ties every pitch; for a partial tie put `~` after the pitch instead (`A3~+G4:1`). Only for a real tie: an arc joining two heads of the same pitch that are adjacent in that voice. An arc spanning several notes, or starting on a different pitch (trill C5·B4 then B4), is a slur: write `(` `)`, not `~` |
| `g` | grace note: takes no bar time. DUR = the printed value (a small 16th = `1/4`, 8th = `1/2`) and is the time it really sounds. Before a note (appoggiatura/acciaccatura): played on that note's beat, the main note starts DUR later. At the **end of a voice** after the last real note (Nachschlag, e.g. the two small notes closing a trill: `A5:4:tr G5:1/4:g A5:1/4:g`): taken from the end of the preceding note, so the next bar is not delayed |
| `s<N>` | this note is printed on system staff N (cross-staff writing) |
| `x` | do not compare this note with the detection (use only with a `# reason`) |

Ornaments without a flag (turn, mordent, written-out trill endings) are written out as normal short
notes, e.g. K.545 m23 turn `B5:1/8 A5:1/8 G#5:1/8 A5:1/8`. `x` removes the **whole token** from the
comparison, and only on the transcription side: to exclude one note of a chord, move it to another
voice (`m52 RH.2: F5:1:x r:3`); a head the detector places at the wrong position cannot be excused with
`x` — fix the geometry (score.yaml, or the package) instead.

## Dynamics of one part (`dyn PART:`)
`m9 dyn Vn1: 0:56 2:64->96` then `m10 dyn Vn1: 0:96`. BEAT counts quarters from 0. A level holds until the next entry of that
part; a ramp `a->b` runs up to it, so always write an entry where the hairpin ends. From its first entry on the part follows only its own
entries; `BEAT:all` gives it back to the general `dyn` (the bar length as BEAT = the end of the bar: `2:64->96 4:all`). Use the general `dyn` for what all parts share and this for what differs
(a solo over an accompaniment, hairpins in single parts, `sf` bars). Where the staff of a player changes, e.g. from `Fl` to an own
staff `Fl2` or back, write the level again.

## `way` (lasting instructions)
`m9 way Vn1: 0:pizz 2:arco`: holds until ended by another word of the same row:
`pizz` / `arco` · `mute` (con sordino) / `open` (senza) · `pont` / `tasto` / `ord` · `stopped` (gestopft, +) / `natural`.
In the MIDI only `pizz` is heard (GM program 45), and only for a string part (programs 40-44, 48, 49) with a channel of its own.

## `players` (two instruments on one staff)
Staves such as `Fl 1.2` or `Hn12` are later split into one track per player, so record who plays every **single line**:
`a2` = both in unison (printed "zu 2", "a 2", "unis.", or one head with stems up and down), `1` / `2` = only that player
("1.", "1ste", "2te", "Solo", or rests printed for the other voice). Write a directive at the first single line of the page
(the state does not cross pages) and at every change; BEAT counts quarters from 0. Chords (top = 1, bottom = 2) and
separate voices `.1` / `.2` need none. No mark at all on the page: use the context (previous page, doubling pairs); a tutti
melody with one stem is normally `a2`; say in a comment when you guessed. Staves with one player (Fl2, Ob2, Cl2, Hn2; and
Fl, Ob, Cl, Hn12 on pages where those are printed separately) need none.

## Voices and staves
- `Part.V` selects voice V of a part. All voices of all parts mapped to a staff are merged by onset for
  verification, so splitting into voices is only needed where rhythms differ.
- Which staff a part is on comes from `score.yaml` (`parts.<name>.staff`, per-system `staff_maps`).

## `ignore` (detector false positives)
`m<N> ignore staff<S>@<X> ...` removes detected heads within 0.5 space of x=X on system staff S of that
measure from the comparison (S and X exactly as `verify` prints them: `detected : D3@3338` on `staff14`).
Use it only after zooming proves the "head" is not a note (beam blob of grace notes, tie end, smudge,
dynamic letter) and say why in a comment. A missed or misread real note is fixed with `x` (or geometry),
never with `ignore`.

## Percussion
Unpitched parts on a 5-line staff (triangle, cymbals): write the **printed** pitch so verify can compare
it, and give the part `drum: <GM key>` in score.yaml (e.g. triangle 81, crash cymbal 49) with channel 9;
the MIDI then plays that key for every note.

## Verification semantics (what `verify` compares)
- Filled noteheads: every non-rest, non-grace note with DUR < 2.
- Hollow heads (DUR ≥ 2): compared for vector PDFs; on scans only if `verify_hollow: true`.
- Pitches are compared as written staff positions (letter + octave, accidentals ignored), after
  undoing transposition and applying 8va ranges and clefs from score.yaml.
- Dense scans (staff spacing < 28 px, set automatically; `dense: true/false` in score.yaml overrides):
  the two heads of a second (one each side of the stem, ~1 head apart) count as one chord; sharps and
  naturals are recognised by their two vertical strokes and not compared.
