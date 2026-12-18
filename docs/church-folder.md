# The church folder

Everything that makes the studio belong to one church sits in one folder, `church/`, beside `studio/`. Swap the folder and the studio
belongs to another church. Another place can be named with `FORGE_CLIPS_CHURCH`.

| In the folder | What it is |
|---|---|
| `church.json` | The church's name, the speaker, words the listener must spell right, the colours, and which font does what |
| `logo-white.png`, `mark.png` | The logo on a clip, and the small mark in the studio |
| `fonts/` | Every font file `church.json` names, and the studio's own web fonts |
| `clip-rules.md` | The rules Claude follows when it chooses and scores moments |
| `studio.css` | The studio's colours and lettering |

`python scripts/church.py` reads the folder and says what it found, or the first thing that is wrong.

`church.json` also takes `place` (town and country, for the post text), `services` (what the calendar shows on each day of the week, `"0"` being Sunday), `words` (the studio's first list of names to spell right) and
`listen` (words this church says often). `clip-rules.md` must keep its section 3, "Choosing": that is the part Claude is given.

**The Forge's folder is not kept by hand.** `python scripts/make_church.py` fills it from `design-systems/the-forge`, so a colour, logo or
rule is still changed in one place: the design system. The studio makes it by itself when it is missing, and makes it again
when the design system or a new version of the studio changes what it is made from. It finds the fonts beside the studio or among the
fonts installed on the computer. `church.json` carries a `made_from` line for this; a folder without that line is kept by hand and is
never written over. The church laptop gets the finished folder from the zip and has no design system: there, a new version of the
studio still brings new names, sizes and words into `church.json`, and the pictures and fonts stay as the zip gave them. The folder is not in the repository, because two of its fonts are paid.

**Where this stands (17 Dec 2026).** The clip engine reads everything from the folder: colours, fonts and sizes, the logo, the speaker,
the listener's words and what Claude is told. The same clip cut before and after the move came out the same in every frame. The studio's
screens take their logo, styling, fonts and the church's name from the folder too, at `/church/...`.

**A new church starts from `church-starter/`.** A copy of the studio with no `church/` folder and no Forge design system copies the
starter to `church/` the first time it opens, and from then on that folder is the church's own. It has a placeholder logo, plain colours,
general clip rules and open-licence fonts (Montserrat and Archivo). Change `church.json`, swap the three pictures, and put your own fonts
in `fonts/`.

**A church makes the studio its own on the look page (18 Dec 2026).** Under "Your church" it writes its name, short name, town and
who preaches most, picks four colours and chooses its logo. The studio writes them into `church.json` and uses them at once, and the next
clip cut carries them. A studio still on the starter says so on Home. A folder filled from a design system (it has a `made_from` line) is
not changed there: its look is changed in the design system. The pages draw captions in the church's own colours, the example is a moment
from the church's latest message, and the wording names no one.

**Not in the form yet:** fonts, the service days, the clip rules and the small mark in the studio's corner. Those are still changed in the folder.
