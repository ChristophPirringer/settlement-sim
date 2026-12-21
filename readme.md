# Settlement Simulator

A web application that generates settlements for Dungeons & Dragons 3.5
from a seed: the same inputs always give the same town.

## What it makes
- **People**: race, age, sex and names, class and level, ability scores, hit
  points, skills, feats, spells, alignment, faith, languages, wealth,
  equipment and personal items. Includes families over several generations,
  couples and the dead. Everyone has a personality, described in a short
  text. Everyone also has looks they share with their family, and a
  drawn portrait when you ask for one. Wizards, sorcerers and adepts may have a familiar.
- **Character sheets**: dice buttons for every roll and damage, hand editing
  with rules warnings, export as the official PDF sheet or CSV.
- **Economy**: businesses and holy sites with owners and staff, the goods they
  sell and their prices, local resources and needs, and guilds.
- **Town map**: districts, streets, walls, water, blocks and buildings,
  gardens, open places and landmarks, seats of power, symbols for businesses,
  your own markers; click anything for a description; download as PNG or PDF
  with its legend.
- **Hooks and rumours**: plot hooks made from the town's own people and
  troubles, with the truth for the DM and a rumour sheet for the players.
- **Outbreaks**: let a disease spread through a settlement and follow it day by
  day on the map; make the deaths real, and undo it.
- **Cults**: choose a deity or cause and a leader, and follow week by week whom
  the cult wins over and when the watch learns of it.
- **Bookmarks and notes**: mark people, businesses, districts and places on the
  map and write notes on people and businesses; both stay when the people are generated again.
- **Saved people and businesses**: keep them in your account and add them to
  any of your settlements.
- **Government**: settlement roles and offices from village to metropolis,
  the garrison and guards.
- **Terrain and character**: climate, terrain, water and conditions (port,
  fortress, haunted, ...) together with sliders (wealth, magic, religiosity,
  ...). They shape everything above.
- **Rules editor**: the superadmin can change the rules data (races, classes,
  feats, spells, deities, businesses, roles, resources, guilds, familiars)
  and reset it to the SRD.

Settlements of up to 120,000 inhabitants can be generated; above 10,000 they
are built in the background, and the page shows the progress when opened
again (closing the browser does not stop it). Notable people
(owners, office holders, the highest levels of each class) are stored in
full. Everyone else gets their character sheet worked out the first time
it is opened.

## Using it
**[Download the program](https://github.com/ChristophPirringer/settlement-sim/releases)**
for Windows, macOS or Linux, unpack it and double-click *Settlement Simulator*. It
opens in your browser; everything stays on your own computer. Because the
program is not signed, Windows and macOS warn you the first time:
**[setup-guide.html](setup-guide.html)** shows what to click, where your data
is and how to update.

If there is no download there yet, or you want to change the program, set it up from the code:

## Working on it
Follow the second part of **[setup-guide.html](setup-guide.html)**. It covers
Windows, macOS and Linux step by step. Download the file or open it from your copy of the
project in a browser; GitHub only shows its source.

In short, with Python 3.13 and Git installed:

```
git clone https://github.com/ChristophPirringer/settlement-sim.git
cd settlement-sim
python -m venv .venv            # Windows: py -3.13 -m venv .venv
.venv\Scripts\Activate.ps1      # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # then put a new SECRET_KEY in .env
python manage.py migrate
python manage.py load_srd
python manage.py createsuperuser
python manage.py runserver
```

Then open http://127.0.0.1:8000.

## Tests
```
python -m pytest
```
The tests run in 8 parallel workers (pytest-xdist, set in `pytest.ini`); the
full run takes about two and a half minutes. Each test file stays on one worker, so the
towns a file shares are built once. For a single file, run it in one
process: `python -m pytest -n 0 tests/test_roles.py`.

## Project layout
| Folder | Contents |
|---|---|
| `engine/` | The rules and generation maths in plain Python, seeded randomness only |
| `rules/` | Rules data (`rules/data/srd/*.json`), reference pages, the rules editor |
| `world/` | Settlements, people, businesses, roles; generation and character sheets |
| `accounts/`, `core/`, `config/` | Accounts, the landing page and the tutorial, Django configuration |
| `desktop/` | The simulator as a program to double-click (`docs/desktop-app.md`) |
| `templates/`, `static/` | Shared page layout, styles and scripts |
| `docs/` | How generation works and why (`generator-design.md`), the app (`desktop-app.md`), the setup log (`00-setup-log.md`) |

## Credits and licence
The program is free software under the GNU General Public License,
version 3 (`LICENSE`). The town map builds on the Medieval Fantasy City
Generator by Oleg Dolya (watabou, github.com/watabou/TownGeneratorOS,
GPL-3.0), credited in the page footer.

Rules data comes from the System Reference Document 3.5 under the Open Game
License (linked in the footer of every page). Business-density
formulas are based on "Medieval Demographics Made Easy" by S. John Ross
(cumberlandgames.com). The official character sheet PDF is not included; see
the setup guide.
