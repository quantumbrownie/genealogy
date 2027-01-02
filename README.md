# Genealogy

An interactive family tree in a single web page, with no build step.

![The fan view, showing an invented family](docs/fan.png)

- **Five views of the tree:** a zoomable fan chart, year rings, branches with siblings and cousins, a sideways chart that opens one side at a time, and a 3D view where each line is one life and height is time. Play the years, look from above, or tap someone to light up how they lead to the centre.
- **Year rings:** the further out someone sits, the earlier they were born, so you can see how far back each branch goes. A birth year that isn't exact shows as a smudge, one that isn't recorded is worked out from the family around them and marked with a question mark, and anyone not proved is hollow.
- **Centre on anyone,** or on a couple, and see their ancestors and descendants.
- **Paths:** see how any two people are related, step by step.
- **Honest about doubt:** anyone who isn't proved yet is drawn pale and striped.
- **Human verified:** on a tree you can edit, tag each entry you have checked yourself. The tag sits beside how sure the tree is.
- **Countries:** colour everyone by the country they were born in, split with the colour of another country if they died there. Read from the end of `birthPlace` and `deathPlace`; when only one is known, only that half is coloured. A country that is only probable, for either, shows as dots.
- **Leads:** open questions sorted into the most promising, those that need a person, dead ends and the rest.
- **In Chinese:** with `nativeLang` set to `zh`, a button turns the page Chinese, including how people are related. See [Chinese](#chinese).
- **Records, timeline, map and story,** all linked to the people they're about.

The family in this repo is invented.

## Try it

```sh
cd app
python3 -m http.server
```

Then open http://localhost:8000. It has to be served, because browsers won't load the data from a page opened as a file. The page also loads D3, TopoJSON and two fonts from the internet.

## Use it for your own family

**Keep your family's data out of a public repo.** Git remembers everything ever committed, so removing something later doesn't really remove it. Put your data in a private repo, and copy `app/` into it.

1. Write your family as `full.json`. `sample/full.json` shows every field in use.
2. Build the copy you'll share:

   ```sh
   python3 tools/build_shared.py full.json app/family.json
   ```

   It drops private notes, hidden people and unproved links. Anyone who may be living is cut down to a name. A missing date counts as living, so read the "Names only" list it prints. Add `--never words.txt` to stop the build if any of those words would appear.
3. Edit `app/config.json`.
4. Put photos in `app/img/` as `<asset>.jpg`, and set `asset` on the record.

To move the tree to another program, export it as GEDCOM:

```sh
python3 tools/gedcom.py app/family.json family.ged
```

## The data

One JSON file with six parts, each a set of entries by id.

**`people`** are the centre person and their direct ancestors. The id is the position: `r` is the centre, then `f` for father or `m` for mother at each step back. So `rm` is the centre's mother, and `rmf` is her father.

**`kin`** is everyone else. `under` is the id of a parent, in either set.

| Field | Meaning |
|---|---|
| `name`, `maiden`, `native` | Name, name at birth, name in another script |
| `born`, `died` | Free text, such as `21 Jul 1863`, `c. 1830` or `after 1851` |
| `birthPlace`, `deathPlace`, `lives` | `Town, region, country` |
| `birthLikely` | The country they were probably born in, when no record says. Shown as probable, and ignored once `birthPlace` is filled in |
| `deathLikely` | The same for where they died. Ignored once `deathPlace` is filled in |
| `livedIn` | A list of places they lived, such as `["Victoria, Australia", "Singapore"]`, for the lived-in band and the Australian states view. Without it, `lives` is used |
| `sure` | `confirmed`, `told` (family memory), `unsure` (striped) or `lead` (no link found yet) |
| `notes`, `work`, `rec` | Text, occupation, ids of records |
| `sex`, `spouse`, `order`, `half` | For kin. `half` means the other parent is someone else |
| `private`, `hide`, `living` | For the shared copy. `private` is a note that is never copied, `hide` leaves the person out, and `living` can be `yes` or `no` |

**`records`**, **`events`**, **`story`** and **`groups`** each list `people` by id.

A record with `status: "lead"` is an open question. It shows on the Leads page instead of with the records. These fields are all optional, and decide where it goes:

| Field | Meaning |
|---|---|
| `rank` | `top` for the most promising, `dead` for a dead end. Leave it out for the rest |
| `place` | Position within its `rank`, starting from 1 |
| `gist` | One line shown in the list. The full `note` opens with a tap |
| `end` | For a dead end, a few words on why, such as `Someone else` |
| `needs` | Things only a person can do, as a list of `{"kind": "To ask", "what": "Ask Peter about the photo", "at": 1}`. They are grouped by `kind` and sorted by `at` |
| `order` | Position among leads with no `rank` |

`build_shared.py` leaves leads out of the shared copy unless you add `--leads`.

## Check for slips

```sh
python3 tools/check_tree.py app/family.json
```

It looks for things that can't be right: a date it can't read, a death before a birth, a parent too young or too old, a child born after a parent died, a marriage after a death, an event that disagrees with the entry, or a link to something that isn't there. It only reports. Clashes involving someone marked unsure are listed as worth a look and don't fail it. For a private tree, give it the database exports instead (`people=FILE kin=FILE records=FILE events=FILE`), and list clashes you mean to keep in a file passed with `--accepted`.

## Settings

`app/config.json`:

| Setting | Meaning |
|---|---|
| `title`, `heading`, `badge` | Browser title, page heading, small label beside it |
| `editable` | `true` turns on editing. See below |
| `showLeads` | `true` shows the Leads page when the tree is read-only. Without it, leads are hidden everywhere on the page, but anyone can still read them in `family.json` if you built it with `--leads`. An editable tree always shows them |
| `nativeLang` | Language code for `native` names, such as `zh` or `el` |
| `zh` | Chinese for the `title`, `heading`, `badge` and `leadsNote`, as `{"English": "中文"}` |
| `home` | A place without a country that matches `match` counts as `name` in the Countries view |
| `places` | Extra map places, as `[name, country code, latitude, longitude]` |
| `near` | Small places to pin at a bigger one nearby |
| `mapCentre`, `leadsNote` | Longitude at the middle of the map, and a note above unproved events |

## Chinese

With `nativeLang` set to `zh`, a 中文 button beside Search switches the page to simplified Chinese and back, and the browser remembers the choice. Menus, dates, countries and family relationships are built in. People with a `native` name are shown by it first.

Your own text is translated in a seventh part of the data, `zh`. Each entry is a list of pairs, one for each paragraph or short phrase, and any id will do:

```json
"zh": { "people-rm": { "pairs": [{ "en": "She kept bees.", "zh": "她养蜂。" }, { "en": "Rivertown", "zh": "河镇" }] } }
```

- The English has to match a whole paragraph exactly. Anything without a match stays in English, so an edited paragraph goes back to English until its pair is updated.
- A place such as `Rivertown, China` is turned round when every part of it is known.
- Paragraphs are split at blank lines. An empty `zh` hides a paragraph that isn't needed in Chinese.
- `build_shared.py` copies a pair only if its English is in the shared copy.
- On a tree you can edit, this is a `zh` collection in the database.

## Editing

The page can edit itself when it runs as a [Claude](https://claude.ai) artifact with a database. Set `editable` to `true` and leave out `family.json`. Everywhere else it is read-only, and you edit the JSON.

**Human verified.** Open someone and tap **Mark human verified** under their name. The tag then sits beside how sure the tree is (`sure`, which says what the evidence shows), and **Undo** takes it off. The tag says a person has looked.

- Each tag is an entry in a `checks` collection in the database, with `person` (their id), `name` and `on` (the date). If the name changes later, the button says **Check again** and the tag goes.
- Entries from before this were links (`people` and `names`). They count for the parent in a parent and child, and for both of a couple. Undoing one writes `{person, off: true}`.
- Groups lists who is verified and, on a tree you can edit, who isn't yet.
- `build_shared.py` copies the tags to the shared copy, view only, without the dates. It leaves out any whose names have changed since, or where the person isn't in the shared copy.

**Evidence for each parent.** A line under a parent's name can say how good the evidence is that they belong there. Tap it for the reason. It is separate from `sure`, which is about the person, and from **Human verified**.

- It comes from `links`, one entry (any id) holding `{"rff": {"grade": "moderate", "why": "…", "settle": "…"}}`. The key is the parent's id, and `grade` is `strong`, `moderate` or `speculative`. `settle` says what record would settle it, and can be left out.
- On a tree you can edit, this is a `links` collection in the database. `build_shared.py` leaves it out of the shared copy.

## Tests

```sh
python3 -m unittest discover tests
```

The page tests need `pip install playwright` and `playwright install chromium`, and are skipped without them.

GitHub Actions runs all the tests on every pull request and every push to `main`, and fails if any are skipped.

## Licence and credits

The code is under the [MIT licence](LICENSE). The map data keeps its own terms:

- Place names: [GeoNames](https://www.geonames.org), CC BY 4.0, by way of the all-the-cities package
- Map: [Natural Earth](https://www.naturalearthdata.com), by way of [world-atlas](https://github.com/topojson/world-atlas)
- [D3](https://d3js.org) and [TopoJSON](https://github.com/topojson/topojson-client)

Built by Justin Brown with Claude.
