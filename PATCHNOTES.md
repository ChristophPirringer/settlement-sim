# Patch notes

Newest version first. Versions are `0.MINOR.PATCH` until the first stable
release (1.0.0): MINOR goes up for new features, PATCH for fixes and small
improvements.

"Generation" is the version of the settlement generator. When it goes up,
existing settlements show as outdated until they are generated again.

Versions up to 0.8.0 were put together afterwards from the commit history.

## Unreleased

## 0.26.1 (2026-12-21)

### Fixed
- The map fixes of 0.25.1 below are in the double-click program too.

## 0.26.0 (2026-12-21)

### Added
- The Settlement Simulator as a program for Windows, macOS and Linux: download
  it, unpack it, double-click it. It opens in your browser and keeps everything
  on your own computer. No Python, no terminal and no settings file needed.
- On the first start the program asks for a name and a password for your
  account. A forgotten password can be replaced in the program's window.
- When you update the program, your settlements are copied first, and rules you
  have changed in the rules editor stay as you made them.

### Fixed
- The d20 icon now shows in the browser tab.

## 0.25.1 (2026-12-21)

### Fixed
- On the town map, fountains, ponds, halls, trees and other landmarks stuck out
  over the edge of small squares and gardens. They now stand inside their place,
  clear of the well and of each other, and are drawn smaller where there is
  little room.
- Trees keep inside their garden or park and off the wings of the houses.
- Houses, squares and gardens no longer reach under the river.
- Walls, gates, towers and bridges no longer cover the houses beside them: they
  are drawn as wide as the street they stand in.
- Harbour cranes reach over the water, whichever way the quay faces.
- The program's icon in the browser tab was missing.

Maps are drawn anew the first time you open them. In some towns this moves a
few houses and squares, so a household or business may be in another building.

## 0.25.0 (2026-12-21)

### Added
- Outbreaks and cults now spread through busy workplaces: an innkeeper, a baker
  or a priest meets people all day, catches a disease sooner and passes it on
  to many more than a bookbinder does. Bakers, butchers, street vendors and
  other food shops count as places people visit, and food and drink spread
  diseases that are caught by eating most of all.
- Cults seek out people who work in such places.
- An outbreak of a disease caught by eating may now start in a food shop.
- Overall, outbreaks and cults are about as large as before. Those you already
  have keep their outcome until you work them out again.

### Fixed
- Deleting a settlement of more than about 30,000 people failed with an error,
  and so could generating its people again. The same goes for deleting an
  account that has such settlements.

## 0.24.0 (2026-12-21)

Generation 39.

### Added
- Buildings of the peoples: every dominant race of a settlement has a building
  of its own, which is also a business and grows with the settlement. Dwarves
  have a forge, later a clan forge and the great forge of the clans; elves a
  grove; gnomes a workshop that ends as an airship wharf; halflings a kitchen
  that feeds the poor; half-orcs a fighting pit that ends as a grand arena;
  half-elves a school of two peoples; humans an archive that ends as a great
  library. They stand on the map with a golden symbol and are in its legend.
  They need the settlement generated again.
- They sell goods of their own, among them clan-forged weapons and armour,
  woven-leaf armour, clockwork, halfling slings and airship passages. An elven
  grove casts spells for hire if elven casters live in the settlement.
- Fighting pits show the day's bouts on their page, with fighters from the
  town, odds, prizes and the result, and a new card for every day.
- A new condition "No airships in this world" for settlements without them.
- For the superadmin: a new race can be given such a building in the rules
  editor (business types), with its stages, goods, spells and bouts.
- A harbour on the map of every town on the sea, a river or a lake (from a
  small town up), with a quay and piers, and a breakwater where it is a
  large sea harbour. It is largest on the coast, smaller on a river and
  smallest on a lake; "A port" makes it larger. Click it for its name, its
  piers, the trades on the water and who runs it; it can be bookmarked.
  Maps show it straight away.
- In cities the harbour has more: a lighthouse at the end of the breakwater
  (a light on the last pier on rivers and lakes), in larger cities a second
  light, in a metropolis a great lighthouse. The number of cranes on the
  quay varies from city to city.
- By the harbour's entrance there is always a harbour office, a customs
  office, a ship chandler, a tavern, a warehouse, a fishmonger and a shipping
  company, as far as the town has them. The harbour's panel lists them.
- Three new offices for towns with a harbour: the quay keeper (every
  harbour has one), the harbour pilot and the water bailiff. They need the
  settlement generated again (it shows as outdated until then).
- The harbour's officials can be told apart in their portraits: beside the
  town's badge a harbourmaster wears an anchor, a pilot a whistle on a cord,
  a water bailiff a small oar and a quay keeper a coil of mooring rope.

### Changed
- Shipwrights, boatmen and other trades on the water gather by the harbour.
- Towns on a river or a lake have harbour offices more often.

### Fixed
- Deleting a race in the rules editor no longer ends in an error page.
- The map no longer flashes dark for a moment when the page opens.

## 0.23.1 (2026-12-18)

Generation 36.

### Changed
- On the map, businesses are spread through their district instead of
  crowding into one or two spots by a main road. Most trades still like a
  busy street; boat trades lie by the water, smelly ones (tanners, dyers)
  at the town's edge, and inns and taverns are spread out, each with its
  own corner of the district. Maps show this straight away.
- A street of taverns or inns now holds only a few of them; the rest are
  spread through the district. This needs the settlement generated again
  (it shows as outdated until then; generation 36).

## 0.23.0 (2026-12-18)

### Added
- A tutorial, under "Tutorial" in the header: pictures of the pages with
  numbered parts and a few words on each. Its chapters cover the whole
  site: making a settlement, the town page, people and character sheets,
  businesses, districts, the map, roles and organizations, story hooks and
  rumours, outbreaks and cults, bookmarks, the library, export and import,
  the rules reference and spells, and (for the superadmin) the rules
  editor. Every page has a small "?" beside its heading that leads to its
  chapter.
- An example town for the tutorial: "Open the example town" makes your own
  copy of the town the pictures show, once, and each chapter has a button
  that opens the matching page in it.

## 0.22.0 (2026-12-18)

Generation 35 (unchanged).

### Added
- Daily life: every inhabitant has a day, worked out from their job, the
  opening hours of their workplace, their faith, family and friends, and a
  little chance: when they sleep, work, eat, run errands, pray, visit
  someone, go for a drink or follow a pastime of their own. Their page
  shows the day hour by hour, with who comes to visit, folded away like the
  secrets until opened, and "Another day" gives that one person a different
  day.
- The town map has a time of day: drag the sun or the moon round a dial,
  in half hours, and the map shows the town then, darker by night. People
  outdoors are dots (on the way somewhere, working outdoors, out shopping
  or for a walk, the watch on patrol), and clicking one shows who it is
  and what they are doing. Clicking a building lists who is inside at that
  hour: the first three, the rest folded away behind "… more inside". A
  large town's day takes a moment to make the first time.
- The town's day can be an ordinary day, a market day, a holy day, a rest
  day or a festival, and is shown on the dial and on people's pages.
  "New day" on the map moves the whole town on to the next one.
- In the rules editor, business types have opening hours and say who comes
  as customers, and professions can have working hours of their own (the
  watch in shifts, criers in the streets, carters on the road).

### Changed
- Far more secrets to draw from: at least ten for every kind of work,
  class, group, office, family situation, wealth, race and faith (758 in
  all, up from 192), and commoners, experts, humans and five more kinds of
  office now have secrets of their own. Secrets already drawn stay as
  they are.
- On a character's page the saving throws have their own "Saves" heading,
  under the abilities.
- After drawing a secret or another day, the page opens again with that
  part unfolded.
- The button on the home page says "New settlement", as in the header.

### Fixed
- A folded prayer among a person's personal items no longer reads
  "Folded prayer to {deity}": it names the god, as newer ones do.

## 0.21.0 (2026-12-17)

Generation 35 (unchanged).

### Added
- Spells opened from a character are worked out for them: their caster
  level, the save DC, the caster level check against spell resistance, a
  touch or ray attack, range and duration in feet and rounds, and the dice
  that grow with the level (a 6th-level bard's hypnotic pattern: 2d4+6),
  each with a roll button. Feats, race and domains count: Spell Focus,
  Spell Penetration, Weapon Focus (ray), the gnome's illusions and the
  domains that add a caster level (Good, Evil, Law, Chaos, Healing,
  Knowledge). A new page lists every spell a character can cast.
- On the rules pages a spell has a caster level box that fills in range,
  duration and the dice for the level typed in, and every plain dice
  expression in a spell's text has a roll button.
- The superadmin can edit the spells' dice and the spell bonuses of feats
  and domains in the rules editor.

### Fixed
- Necklaces no longer lie over an office holder's stole; they pass under it.
- A single side braid or two braids no longer hang in the air beside the
  neck; they fall against the neck and over the shoulder.
- The character sheet PDF no longer fails for some office holders whose
  cape or sash shows the town's arms.
- Roll buttons and their results sit in the middle of the line, and the
  number sits in the middle of its die.

## 0.20.0 (2026-12-17)

Generation 35 (unchanged).

### Added
- People have secrets: most adults two or three, office holders three to
  five. Each is embarrassing, ruinous or deadly (the serious ones rarer, and
  more common among evil people), fits who they are (work, class, group,
  office, family, wealth, race, faith) and says who knows and what would
  happen if it came out. Now and then one goes against the grain, like the
  gang boss who secretly feeds orphans. They are drawn the first time a
  person's page is opened, folded away under "Secrets", and can be edited,
  removed, added to or drawn again. Not on the printed sheet.
- A new kind of plot hook, "A deadly secret", made from people's deadly
  secrets, with rumours about them.
- Holders of the town's offices wear its colours in their portraits and
  descriptions, each kind of office its own way: rulers a mantle of state,
  mayors and reeves a chain of office with the town's arms, judges a
  shoulder cape, councillors an open gown, commanders and officers a sash,
  heralds a tabard with the arms (a town crier a coat in both colours),
  envoys a medallion on a ribbon, clerks and the town's mages a stole, and
  keepers of markets, tolls and the harbour a badge. The larger and richer
  the town, the finer they are: wool and pewter in a village, fur, silver
  and enamel in a town, ermine and gold in a great city or a capital.
- Organizations have a sign of their own, shown on their page. A
  mercenary company rides under a standard whose colours and beast or weapon
  follow its name (the Black Boars bear a black boar); its members wear its
  badge, its officers a sash in its colours. An adventuring party has a
  round badge that its members pin on. A criminal group has no arms, only a
  secret mark scratched in chalk.
- Four new charges for coats of arms: wolf or hound, lion, bear, and spear
  or lance.
- Coats of arms can have a helmet with mantling, a wreath and a crest
  (plumes, wings, horns or the main figure), and supporters holding the
  shield (lions, bears, wolves or stags). Great towns often get supporters,
  now and then a helmet; both can be chosen in the arms editor.
- Long pages have two arrows on the right that jump to the top and the
  bottom of the page.
- The superadmin can set each race's colours of skin, hair and eyes for
  portraits in the rules editor, with colour pickers and the words the
  descriptions use. A race's page shows its colours.
- A character's page has links to Combat, Skills, Spells (for those who cast
  spells) and Social that stay in view: left of the sheet, half-way down the
  window like the arrows on the right, on a wide screen; along the top on a
  narrow one.

### Fixed
- A shawl no longer hides the watch's tabard.
- The buckle on the strap of a slung lute, bow or spear sits on the strap.

## 0.19.0 (2026-12-17)

Generation 35.

### Added
- While a disease outbreak is made real, the sick show it in their portraits and
  descriptions: pustules, rashes, sores, fever flush, sweat, pallor, dark rings or
  clouded eyes, depending on the disease, and more strongly when bedridden.
  Some who recover keep pockmarks.
- Businesses have a standing, from humble to splendid, after the wealth of
  their district: a theatre in a poor quarter is a plain one, in a rich one
  a splendid one. What they sell and their prices follow their district too.
  The standing shows on the business page and list and can be edited, and
  the page describes the place by it: its building, who comes, how fine its
  wares are and how business goes.
- Small cities and larger have organizations: the city watch, mercenary
  companies and adventuring parties, made of people who already live there,
  with ranks that fit their size, class and level (captain, chaplain,
  quartermaster, sergeant; commander, investigator; leader). Criminal
  organizations (thieves' guilds, assassins, smugglers, with a boss,
  spymaster, fence and enforcers) come only when "Criminal organizations" is
  ticked for the settlement. Each has a page; its members show it on theirs,
  and the owner can rename them and change their members and ranks.
- Five new kinds of story hooks about these groups: an unpaid company,
  deserters, a war between gangs, a bought watch officer and a party that
  never came back.
- The city watch wears the town's colours: a tabard in the two colours of
  the settlement's coat of arms, with the arms on the chest; commanders and
  captains have a gilt edge, investigators only a small badge.
- Buttons for starting an outbreak or a cult and for editing a character
  sheet have icons, and "Write a note" has its own sticky-note icon.

### Fixed
- Necklaces worn over full plate pass under the gorget instead of lying
  across it.
- The gilt edge of shoulder plates follows their outline, and the buckles on
  straps lie along the strap instead of standing as upright squares.

### Changed
- Everyday places (taverns, bakers, barbers, chapels, theatres and the like)
  are found in every neighbourhood instead of crowding into the districts of
  their trade. Inns, stables and caravanserais lie at the market, by the
  gates and outside the walls.
- Watch houses are more common where monsters threaten, on the frontier and
  in bandit country.

## 0.18.0 (2026-12-16)

Generation 34.

### Added
- Portraits show every kind of armour: padded, leather, studded leather, hide,
  chain shirt, chainmail, scale mail, breastplate, splint mail, banded mail,
  half-plate and full plate each look different. Before, only mail and plate
  showed.
- Everyone who owns armour now wears it in the portrait. Before, about one in
  five did not.
- Spears, polearms, bows and crossbows that people own are slung over their
  shoulder in the portrait, with a strap or the bowstring across the chest,
  and archers with arrows carry a quiver. The description names them.
- Bards and others who own a musical instrument carry it on their back in the
  portrait: a lute, bagpipes or a drum, after the instrument they play best.
- From 3rd level, everyone whose class can wear armour owns some, and
  adventurers spend most of their wealth on gear, keeping 10% (at 3rd level)
  to 20% (from 15th) in coin. Archers carry a buckler. Settlements show as
  outdated (generation 34); generate them again to apply this.
- Holy symbols show their deity's emblem, such as Pelor's sun face or Moradin's
  hammer and anvil. The holy symbol hangs on its own chain below any other
  necklace, so people can wear both, and the description names the deity.

- Every settlement has a coat of arms, drawn by the rules of heraldry from what
  the settlement is known for, its land, water, people and main faith. Larger
  and richer towns get more elaborate arms: divided fields, borders and bands,
  a wall crown with more towers, branches and crossed swords or keys around the
  shield. Holy cities and pilgrimage sites always bear their god's emblem.
  "Draw another" makes new arms, and the arms can be edited by hand, with the
  picture following each change. Figures never overlap the lines, bands,
  borders or other figures around them, and keep a margin from them. The shield is on the settlement page, and a
  banner of the arms hangs in the corner of the map and its downloads.
- Necklaces and pendants show over armour too.
- Slung weapons and instruments in portraits are drawn close to life size
  against the head and shoulders, yet stay within the picture. Before, a
  crossbow looked like a toy. Spears, polearms and longbows reach up to the
  top of the picture, and a crossbow is slung across the back with its prod
  behind the shoulder.

### Changed
- People who own armour, weapons or a holy symbol may look a little different
  from before. Their faces are the same.
- Portraits load faster: their files are about a third smaller and are sent
  compressed, at about a quarter of their size. They look the same.

## 0.17.1 (2026-12-15)

### Fixed
- Braids in portraits grow out of the hair instead of hanging beside the neck,
  and look plaited.

## 0.17.0 (2026-12-15)

### Added
- Dwarves, gnomes, halflings and half-orcs have looks and portraits too, so now
  every race has them. Dwarven men wear braided, forked or long beards, gnomes
  have large ears, wild hair and sometimes goggles, halflings curls and
  sideburns, half-orcs tusks and grey or greenish skin.
- Many more everyday clothes: smocks, tunics with a border, laced shirts, vests,
  kirtles, shawls and fur collars, some striped, checked or patched, some with
  a kerchief.
- Women of 18 and over have a womanlier figure in portraits, and some wear
  gowns, kirtles or shirts with a lower neckline.

### Changed
- Many people wear different clothes in their portrait and description than
  before. Their faces are the same.

## 0.16.0 (2026-12-15)

### Added
- Elves and half-elves have looks and portraits: pointed ears, their own eye
  and hair colours, hairstyles and clothes. Half-elves take after both the
  human and the elven side of their family.
- Much more jewellery in portraits and descriptions: chains with eight kinds of
  pendants, cords with a tooth, a shell or carved wood, beads, pearls, ribbons,
  torcs, chains of office, six kinds of earrings, brooches and four kinds of
  circlets. What someone wears goes with their wealth.

### Changed
- "Start an outbreak here", "Start a cult here" and "Edit character sheet" are
  buttons beside "Save to my account" on a person's page. The first two are
  buttons on the pages of businesses and districts too.
- Because of the new jewellery, some humans wear different pieces than before,
  and a few have different scars or dirt on their face. Their faces are the
  same.

## 0.15.0 (2026-12-15)

### Added
- Click a portrait to see it large over the page.
- The PDF character sheet of a person with a portrait shows it in the upper
  right corner of the first page, in place of the logo.

### Fixed
- Necklaces in portraits go round the neck and under collars, hoods and
  cloaks, earrings are no longer hidden by the ears, and circlets follow the
  hair.

## 0.14.0 (2026-12-15)

### Added
- People have looks, starting with humans: height and weight (feet and pounds,
  and metric), eyes, hair and skin, and a short description of their
  appearance on their page. Children take after their parents.
- "Create portrait" on a person's page draws their portrait: their own face,
  hair, beard and age, the clothes or armour they own, and scars, dirt or soot
  from the life they lead. "Remove portrait" puts the placeholder back.
- The PDF character sheet has height, weight, eyes, hair and skin filled in
  for humans.

## 0.13.1 (2026-12-15)

### Added
- A married person's marital status names their spouse, with a link.

### Fixed
- A person's page is no longer wider than the window, also on a phone.

## 0.13.0 (2026-12-15)

### Added
- When an outbreak or cult is made real, everyone it has reached has a note on
  their page: ill since which day, recovered, died of it, member, fanatic,
  leader, arrested and so on, and from whom they have it. Undoing it takes the
  notes away. A day on which nobody has died yet can be made real too.
- Choose how many of the town's healers look after the sick, how many casters
  use remove disease, and how many shrines, chapels and temples preach against
  a cult. All of them are the default.

### Changed
- On a person's page, moving the household is part of "Lives in", and its
  button is as high as the field beside it.
- What the town does against an outbreak or cult is easier to read: tick each
  measure and choose the day or week it begins. Next to the healers and to
  remove disease you now see how many patients and cures the town can manage.

## 0.12.0 (2026-12-15)

### Added
- Outbreaks: let a disease loose in a settlement and see whom it reaches, day
  by day, for up to a year. It starts with a person, a business, a place or a
  district. Everyone makes the saving throws of the rules; households, family,
  work, taverns and temples, and the district decide who meets whom, each with
  a slider. A day slider moves the map, a curve and the list of who caught it
  when and from whom.
- What the town does about it: the sick stay at home, venues or districts
  close, healers look after the sick, remove disease is cast, each from a day
  you choose. The days are filled in to suit the settlement.
- "Make the deaths real" lets the dead of a day really die in the settlement,
  and one click undoes it.
- Cults, on the same page: choose a deity or a cause, an alignment (it need not
  be evil) and a leader, and follow week by week for up to a year who becomes
  curious, a member or a fanatic, who turns away and who is arrested. Adults
  make Will saves against the leader's Charisma; alignment, faith, poverty,
  widowhood and personality make them more or less open to it. It spreads
  mostly among family and friends, until someone tells the watch.
- A week of a cult can be made real too: its members take its faith, its
  fanatics also its alignment, and one click undoes it.
- Cities whose people are not generated show the averages of each district.
- Diseases: a new page in the rules menu with the ten of the SRD, and
  diseases of your own that only you see.

### Fixed
- The buttons at the top of a settlement's page have their normal height
  again; they go on in a second row when there is no room.

## 0.11.0 (2026-12-15)

### Added
- Hooks and rumours: a new page per settlement with plot hooks made from its
  own people, businesses, offices and troubles. Each has a situation, what is
  really going on, someone who knows something, what happens if nobody acts,
  and two or three rumours (true, half true or false) with the place to hear
  them and a Gather Information DC. 33 kinds of hooks; how people ask, what
  they are after and how they react follows their alignment and character.
- The hooks stay as they are. Replace or remove single ones, add more, draw
  others, mark them as played, bookmark them or write a note on them. When
  you generate the people again there are new ones; played, bookmarked and
  noted hooks stay.
- "Rumours for the players": the rumours without the truth, to print or read
  aloud.
- The pages of people and businesses show which hooks they are involved in.
- Hooks are part of the settlement's ZIP export.

### Fixed
- The people list no longer says that households come later.

## 0.10.0 (2026-12-15)

### Added
- Bookmarks: mark people, businesses, districts, and buildings, squares and
  parks on the map, and find them again on the settlement's new page
  "Bookmarks and notes". The menu under your name at the top right has those
  of all your settlements together.
- Notes: write a note on any person or business, under the name on their
  page. Only you can see it. It carries the day and time you wrote it, and
  the icons beside it edit (text and time) or delete it.
- Town map: symbols for businesses and holy sites (inns, smiths, temples,
  mills and so on) with a legend that has one line per symbol. From afar the
  map shows the rarer ones, the rest as you zoom in; switch any of them off,
  or click a name to see only that. Cities too large for single buildings
  have them too.
- Town map: place markers of your own, with a name, a symbol and a
  description. They are listed under the map, with icons to edit and delete
  them.
- The rules editor has the map symbol of each business and district type.
- The legend of a downloaded map shows the symbols, in two columns if needed.
- Save people and businesses to your account and add them to any of your
  settlements, without files: "Save to my account" beside the bookmark
  button on their page (press it again to remove the copy), "My saved people
  and businesses" in the menu under your name.
- Times are shown in your own time zone.
- Bookmarks and notes stay when you generate the people again, and are part
  of the settlement's ZIP export. If someone is no longer there afterwards,
  their note is kept in the list under "No longer found".

## 0.9.0 (2026-12-15)

### Added
- Every adult inhabitant has a character description on their page: a short
  portrait drawn from their personality type, alignment, work, family, friends, enemies,
  faith and fortunes, with the full list of their traits below it. Some hide
  that they are evil, or do good in secret. Existing
  settlements have them too, without generating again.

## 0.8.0 (2026-12-15)

Generation 33.

### Added
- Town map: houses on their plots, a market square, named open places, about
  150 landmarks, gardens, and the seats of power as large numbered buildings.
  Click a building for its description.
- Map layout options for walls, castle, outside districts and gates.
- Map download as PNG or PDF, with the legend beside the map.
- Settlements of up to 120,000 inhabitants. Above 10,000 they are generated in
  the background, also when the browser is closed.
- Loading dialogs for slow pages.
- What a settlement is known for is shown beside its name.
- Percentages in the people summaries, and a link to everyone with more than
  one class.
- The rules editor checks resources, stock and items for gaps when saving.

### Changed
- The ability score method is now one setting for everyone, in the rules
  editor. The personal Settings page is gone.
- Holy sites are a table beside the deity followers; the people list no longer
  repeats the deities.
- An elf's racial weapon proficiencies are listed with the feats.

### Fixed
- 36 local resources that no business sold now have stock entries.

## 0.7.0 (2026-12-14)

Generation 32.

### Added
- Districts for settlements from small town up, each with a type, wealth,
  neighbours, walls and water, and racial quarters set by the segregation
  slider.
- Businesses are placed in districts, and trades that cluster get their own
  named streets.
- Households live in districts according to wealth, workplace and race.
- Districts and streets can be renamed, and businesses and households moved by
  hand.
- First town map: districts, blocks, walls, roads and water, with information
  on click.
- A collapsible side menu for the rules, and a Create settlement button on the
  home page.

### Changed
- The project is now under the GPL-3.0 licence.

## 0.6.0 (2026-12-12)

Generation 30.

### Added
- Multiclassing and the 15 SRD prestige classes.
- Sixteen personality types, and relationships between inhabitants: close
  friend, amicable, adverse and hostile.
- Official fees for town halls, courts, tolls, guild halls and similar places.
- A progress dialog while generating, and a 3D d20 on the landing page.
- A setup guide for Windows, macOS and Linux.

### Changed
- Only notable people are worked out in full when a settlement is generated.
  Everyone else gets their details when their sheet is first opened.

## 0.5.0 (2026-12-12)

### Added
- 261 settlement roles and offices, with their holders and vacancies.
- Business stock with prices, set by each business's fortune and the size of
  the community.
- Names for businesses.
- Settlement tags for climate, terrain, water and conditions.
- Local resources and needs, and guilds.
- Familiars for wizards, sorcerers and adepts.
- Roll buttons for d20 checks and damage on the character sheet.
- Magic items, and spoken languages that reflect family and neighbours.
- Character sheet export as PDF, and settlement export and import as CSV/ZIP.

## 0.4.0 (2026-12-11)

Generation 17.

### Added
- Families over several generations, personal faith, skills and holy sites.
- SRD spells, feats, class features and domains, with reference pages.
- Alignment, following the rules of class and deity.
- Rules editor for the superadmin, with a reset to the SRD.
- Hand editing of character sheets and businesses, with rules warnings.
- Wealth, equipment and personal items for every inhabitant.
- A page for each business, and a sortable people list.

### Changed
- Player character classes make up 3% of the population.

## 0.3.0 (2026-12-11)

Generation 11.

### Added
- Ability scores, hit points and combat numbers.
- Marital status, couples and courting, including same-sex couples.
- 132 more business types and 563 professions; people work at the
  settlement's businesses.
- Garrisons, guards and militia.

### Changed
- Community sizes and the highest level per class follow the 3.5 DMG.

## 0.2.0 (2026-12-09)

### Added
- The first generated people: race, sex, age, class and level.
- Names in the style of each race.
- Racial traits that affect the numbers.

## 0.1.0 (2026-12-07)

### Added
- Accounts with sign-up by invitation, and moderators.
- Reference pages for races, classes and deities.
- Settlements from a seed, with previews of their races, classes, deities and
  businesses.
