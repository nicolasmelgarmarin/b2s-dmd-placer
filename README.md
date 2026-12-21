# B2S DMD Placer

*[Leer en español](README.es.md)*

Adds the **score view DMD window** of the Visual Pinball 10.9 B2S plugin to
your `.directb2s` backglass files, for all your tables at once.

> **It is for the third screen, the full DMD one ("score view")**: the DMD is
> placed on the score view image that the `.directb2s` shows on that screen,
> **not on the backglass screen**. It is meant for cabinets with a dedicated
> DMD screen (usually a small LCD under the backglass) that shows an image
> with the DMD inside it. The backglass image is left as it is.

## Quick usage

1. **Download** `B2S-DMD-Placer.exe` from the
   [releases page](https://github.com/nicolasmelgarmarin/b2s-dmd-placer/releases)
   and run it (no installation needed).
2. **Tables folder**: choose the folder with your tables (`.vpx`) and their
   backglasses (`.directb2s`). Subfolders are scanned too, so the VPX 10.9
   layout (one folder per table) works.
3. **DmdDevice.ini file** (optional): if you come from VPX 10.8, the DMD
   window of your tables was probably already placed on the third screen, and
   that is stored in `DmdDevice.ini` (usually in `VisualPinball\VPinMAME\`).
   Choose it and the application checks the tables that already had their
   score view DMD set up.
4. Press **Scan tables**: every table is listed, and the ones found in
   `DmdDevice.ini` are already checked.
5. **Review** which tables to modify (check or uncheck them).
6. Press **Find DMD positions**: the DMD area of each checked table is found
   automatically from its score view image. Nothing is written yet.
7. **Check** the positions where needed with **View / edit position…**, and
   adjust them by hand (also where the position could not be found). The
   window has **Previous / Next table** to review them one after another.
8. Press **Apply changes** to modify the checked tables (a backup of each
   file is kept by default).

Then, in VPX 10.9, make sure the B2S plugin has
[priority on the score view](#vpx-109-setting-give-the-b2s-plugin-priority-on-the-score-view).

![Screenshot](docs/screenshot.png)

## The problem

Up to VPX 10.8 the DMD of the third screen (full DMD / "score view") was a
separate window (dmdext, `DmdDevice.ini`) placed over the backglass software's
score view image.

In VPX 10.9 the backglass is drawn by the **B2S plugin**, inside VPX, and the
DMD has to be added to the score view image of the `.directb2s` as a *DMD
display*. Its position is stored **inside the `.directb2s`**, not in an
`.ini`. Out of the box, the third screen shows the score view image with an
empty, black DMD window.

Doing it by hand means, **table by table**:

1. launch the table and open the B2S plugin editor;
2. add a *DMD Display*;
3. put it on the *ScoreView* window;
4. adjust its position over the DMD window of the image (or press *Detect
   position*);
5. save, which writes it to the `.directb2s`.

…and again for the next table, and the next one. **This application does it
for all the selected tables at once**, with the same detection as the
plugin's button, and lets you adjust by hand the tables where it is not right.

## VPX 10.9 setting: give the B2S plugin priority on the score view

Several plugins can draw on the score view window (for instance B2S and
Nixie, which draws a plain DMD on black). VPX uses, among the ones with
something to draw, the one with the **highest priority**; all of them start
at 0, so it is not guaranteed that the B2S plugin is the one used.

Raise the priority of the B2S renderer for the score view, in the VPX 10.9
settings: in the in-game settings of the *Score View* display, the
*B2S Backglass & FullDMD* renderer, or directly in `VPinballX.ini`:

```ini
[ScoreView]
Priority.B2S = 100
```

(0 to 100, higher wins). The same line in a table's own `.ini` (next to the
`.vpx`) changes it for that table only.

## What it writes

The same section the plugin saves, appended to the `.directb2s`:

```xml
<Displays>
    <DMD Target="ScoreView" X="160" Y="572" W="1600" H="400" GlassRoughness="0.1"/>
</Displays>
```

* `X`, `Y`, `W`, `H`: the DMD area, in pixels of the score view image
  (`Images/DMDImage` of the `.directb2s`), origin at the top left.
* `GlassRoughness="0.1"`: the value the plugin gives a newly added display.

The area is found (with **Find DMD positions**) with a port of the plugin's own *Detect position*
algorithm (`SearchDmdSubFrame` in `plugins/b2s/DMDOverlay/DMDOverlay.cpp` of
[vpinball](https://github.com/vpinball/vpinball)), so the result is the one
the button gives inside VPX. It looks for the largest dark rectangle of the
image, favoring wide and centered ones, and fits it to the DMD aspect ratio.

Only that section is inserted, before `</DirectB2SData>`: the rest of the file
is kept byte for byte. If the file already has a `<Displays>` section, only
its **score view** `<DMD>` elements (`Target="ScoreView"`) are replaced: a DMD
placed on the backglass screen, and any other element, is kept as it is.

## Which tables are selected

Scanning looks for every `.vpx` in the tables folder **and all its
subfolders** (VPX 10.9 keeps each table in its own folder) and its backglass:
the `.directb2s` with the same name in the same folder. The list shows each
table's folder, relative to the chosen one.

* The **ROM** of each table is read from its script (`Const cGameName = "…"`;
  commented lines, such as alternative color ROMs, are ignored).
* A table is **checked** when its ROM has a section with a virtual DMD
  position (`virtualdmd left/top/width/height`) in `DmdDevice.ini`: it showed
  its DMD on the third screen with dmdext. Sections named after the table
  (originals without ROM, e.g. `[JAWS (Original 2013)]`) are matched too.
* `DmdDevice.ini` is **optional**: without it no table is checked
  automatically, check them by hand.
* A table with a saved **manual position** is checked too.

| Color | Meaning |
|---|---|
| Green | Checked: modified when applying changes (once its position is found) |
| White | Not checked: ROM not found in `DmdDevice.ini` (can be checked by hand) |
| Red | Unchecked: already has a score view DMD (checking it replaces it), or the DMD found is too small (set its position by hand) |
| Grey | No `.directb2s`, or no score view image in it: can't be modified |

Click the ✓ column (or press space, or double click) to check or uncheck a
table.

* **Filter** (above the list, `Ctrl+F`): shows only the tables whose name or
  ROM contains the text typed. *Check all*, *Uncheck all* and *Check
  DmdDevice.ini ones* only change the tables shown; *Apply changes* applies
  every checked table, shown or not (the confirmation says how many are
  hidden).
* **Jump to a table**: with the list focused, type a letter to go to the first
  table starting with it; the same letter again goes to the next one. Several
  letters typed quickly look for a table starting with them.

## Finding the positions

**Find DMD positions** finds the DMD area of every **checked** table, after
asking for confirmation. It only reads the files: nothing is written until
*Apply changes*.

* A table whose `.directb2s` already has a score view DMD is searched like the
  others: its position is found again from the image (the existing one is not
  used).
* A checked table that already has a position (found before, or set by hand)
  is skipped. To search one again, right click it and choose **Forget found
  position**.
* An area **narrower than half the image** is not accepted: it is usually a
  dark gap of the artwork, not the DMD window (a false positive). The table
  reports it, is **unchecked and shown in red**, and its position has to be
  set by hand.
* The status of each table shows the position found, *Position not found yet*,
  or why it could not be found (then set it by hand with *View / edit
  position…*).
* Found positions are kept in the list (`session.json`) until the tables are
  scanned again.

**Apply changes** only writes positions already known: if a checked table has
no position yet, it lists them and stops without changing anything, until
every checked table has one (found or manual) or is unchecked.

## Viewing and adjusting the position

Select a table and press **View / edit position…** (or right click it). The
score view image opens, centered over the main window, with the DMD area as
a red rectangle. It shows the position the table already has:

1. its manual position;
2. else the position found by *Find DMD positions*;
3. else the score view DMD the `.directb2s` already has.

**Nothing is calculated when a table is shown**: a table with none of them
shows only its image ("No position yet"), and its position is only calculated
when you press **Calculate automatic position**. The bottom right corner of
the window says which position is shown.

The window stays open to **review one table after another**: **◀ Previous
table** / **Next table ▶** (or Page Up / Page Down) go through the tables of
the list that have a score view image, in the list's order and with its
filter (filter or sort the list first to review only some of them). The top
right corner shows "Table 12 of 134" and whether the table is checked, and the
main list follows the table shown. The next table is read in advance, so it
usually appears at once. With unsaved changes, moving to another table asks
first: *Yes* saves them and moves on, *No* drops them and moves on, *Cancel*
stays.

![Position editor](docs/editor.png)

* drag the rectangle to move it, drag its handles to resize it, or type the
  values; arrow keys move it by 1 pixel (Shift: 10);
* *Keep the DMD aspect ratio* fits the rectangle to the DMD proportion as soon
  as it is checked, and keeps it while resizing or typing a width or height;
* the blue dashed rectangle is the automatic position, for reference;
* **Save** (Ctrl+S) **checks the table** and keeps the window open:
  * if you moved or resized the rectangle, it is kept as the table's **manual
    position**, used instead of the automatic one when applying changes.
    Manual positions are kept in the settings until a new automatic
    position is calculated or the tables are scanned again;
  * if you didn't touch it, the automatic position is accepted as it is and
    stays **automatic** (kept as the table's found position), so the *Manual*
    counter only counts the tables you corrected by hand;
* **Calculate automatic position** runs the detection on the image (if the
  table has a manual position, it asks first and forgets it). The result is
  shown as "Calculated, not saved": **Save** accepts it as the table's
  automatic position (or as manual if you adjust it first). If nothing
  usable is found, a rectangle is placed in the middle for you to adjust;
* **Remove DMD** is for backglasses that shouldn't have a DMD: the rectangle
  disappears and, on **Save**, the table forgets its manual and found
  positions and is unchecked, so *Apply changes* leaves it alone
  (*Calculate automatic position* brings a rectangle back). It doesn't edit the
  `.directb2s`: a score view DMD already in the file stays there;
* **Esc** (or *Close*) closes the window; with unsaved changes it asks first.

A manual position is set on the score view image of the backglass: if that
image changes size later (a new version of the backglass), it is not applied
and the table reports an error until it is adjusted and saved again.

## Safety

* Asks for confirmation before changing anything.
* Keeps a copy of each original file as `.directb2s.bak` (optional, on by
  default). An existing `.bak` is never overwritten, so it always holds the
  original file.
* Writes to a temporary file and renames it over the original: a failure
  can't leave a truncated backglass.
* Checks that the result is valid XML holding the new display before saving.

## Installation

**Windows, no Python needed**: download `B2S-DMD-Placer.exe` from the
releases page and run it.

**From the sources** (Windows, Linux, macOS), with Python 3.10 or later:

```
python -m pip install -r requirements.txt
python launcher.pyw
```

On Windows, `run.bat` does both (it creates a `.venv` the first time).

## Options

* **DMD aspect ratio**: 4:1 for 128×32 DMDs (most tables), 3:1 for 192×64,
  8:1 for 128×16 (some Data East tables). It is used when finding the
  positions: process tables with other DMD sizes separately (a position found
  with another ratio counts as not found). Inside VPX the plugin
  uses the real size of the DMD of each table.
* **Keep a backup**.
* **Theme** (top right): light, dark, blue (navy with light blue buttons), or the
  Windows setting (*system*).

Settings (including the manual positions) are saved in `%APPDATA%\B2S-DMD-Placer\config.json` (Windows),
`~/.config/B2S-DMD-Placer` (Linux) or `~/Library/Application Support`
(macOS).

**The list is kept too** (`session.json`, same folder): the tables found,
their check marks, statuses and found positions, the filter and the sort order are saved on
every change, so the application opens as it was left, even after a crash,
without scanning again.

**Scan tables starts from scratch**, as on the first run: it asks first, then
deletes everything saved so far (the list, check marks, statuses, found
positions and manual positions) and reads the tables again. The folders and
options are kept, and changes already applied to the `.directb2s` files are
not undone. Scan again after adding, removing or replacing tables or
backglasses, or to start over.

## Limitations

* `DmdDevice.ini` is a good hint, not the truth: a table using the global
  virtual DMD position has no section of its own (check it by hand), and a
  section may exist for a table that doesn't need the window (uncheck it).
* The detection finds the dark area of the image. On artwork without a clear
  dark DMD window, check it with *View / edit position…* and adjust it.
  The same goes for a DMD window drawn with a faint dot pattern inside (for
  example *Fish Tales*): the detection, like the plugin's own, may pick only
  a small clean part of it.
* The `<Displays>` section is read by the B2S plugin of VPX 10.9 builds from
  December 2026 on; other B2S tools ignore it.
* Scanning reads every `.directb2s` in full (they hold the images), so the
  first scan of a large collection takes a while.

## Development

```
python -m pip install -r requirements.txt
python -m unittest discover -s tests -t .
```

The tests check, among other things, that the fast (numpy) detection selects
exactly what a line by line transcription of the C++ code selects. Two tests
run on real files when given:

```
set B2S_SAMPLE=C:\path\Table.directb2s
set B2S_EXPECTED=160,572,1600,400      (the area the plugin saved for it)
set VPX_SAMPLE=C:\path\Table.vpx
set VPX_ROM=afm_113b
```

Build the Windows executable with `build_exe.bat` (or
`pip install -r requirements-build.txt` then `python build_exe.py`); it runs
the tests first. `B2S-DMD-Placer.exe --selftest` checks a build.

## License

GPL-3.0-or-later (see [LICENSE](LICENSE)): the DMD detection is a port of
Visual Pinball code, which is GPLv3+.

The look comes from the [Sun Valley ttk theme](https://github.com/rdbende/Sun-Valley-ttk-theme)
(`sv-ttk`, MIT license).
