# Changelog

## Unreleased

- Dataset Summary: grouping by `PA_APER` puts angles that differ by less than 1° from their neighbour in
  one group (also across 360°/0°), titled with the range, e.g. `PA_APER = 14 – 14.8`. Other keywords
  still group by exact value (`dataset.GROUP_TOLERANCE`).
- Recipe Builder: *Add keyword…* adds keywords a step takes through `**kwargs` (e.g. pyKLIP options for
  `do_psf_subtraction`: `numbasis`, `annuli`, `mode`, …). The step catalog now records the `**kwargs`
  name and, by reading the step's source, the functions they are forwarded to and those functions'
  arguments, which the dialog offers by name with type, default and description. Older cached catalogs
  load unchanged and fall back to the names quoted in the docstring until rebuilt. Extra keyword rows say
  where they go; an empty value or *Reset argument* removes them.
- Status Console: *Open outputs in Builder* (View menu, Ctrl+B) starts a new Recipe Builder recipe whose inputs
  are the files the selected recipe wrote. When its input list was split into several recipes (Builder or
  Parser split rules), the outputs of every part go in together, and the button says how many parts; if some
  parts have not finished, it asks first. For chained recipes it takes the last recipe of each chain.
- Recipe Builder: loading a template keeps the input files and output folder already set (as *Start from
  recipe file…* did), so files sent from the Status Console or the Dataset Summary survive picking a template.
- A **Window** menu in every window (the macOS top menu bar; each window's menu bar on Linux and Windows)
  lists the open corgidrp GUI windows, checks the current one and brings the chosen one to the front
  (Ctrl/⌘ 1–9 for the first nine; minimized windows are restored). It also has Minimize (Ctrl/⌘ M),
  Zoom / Maximize and Bring All to Front. `ThemedWindow.add_help_menu` adds it just before Help.
- Dataset Summary: Ctrl- or Shift-click selects several groups. *Send to Recipe Parser* / *Recipe Builder*,
  *Copy paths*, *Save file list…*, *List files…* and corgicam use all of them together (each file once); the
  keyword and file panes follow the last group clicked.
- Status Console: recipes with `process_in_chunks` show progress across every chunk. The walker repeats
  the step list for each chunk of `chunk_size` files, which used to fill the bar after the first chunk and
  mix chunks in the step strip. The bar now counts steps × chunks, the step line reads
  *Chunk 2 of 4 · Step 3 of 6*, the queue's Progress column shows the chunk, the step strip follows the
  current chunk (times summed over chunks), and a failure message names its chunk.
- Status Console: every run writes its full log (command, output, traceback, final status) to
  `~/.corgidrp_gui/queue/<job id>_<recipe>.log`, next to its recipe. It is kept after the job leaves the
  queue or the GUI closes; **Details** shows the path, and after a restart Details and the job's log pane
  read it back from the file.
- Recipe Builder: *Start from recipe file…* (button under the Template label, File menu, Ctrl+Shift+O) uses an
  external recipe JSON as the starting point, like a template. It keeps the input files and output directory
  already set, and *Reset to template* returns to the file. The start buttons moved to their own row so the
  template name is no longer cut off.
- Dataset Summary: a search box above the keyword table (Ctrl+F, Esc clears). It finds keywords by name,
  kind, description or value, across every header keyword of the selected group, not only the catalogue.
  Name matches come first. "Only keywords that vary" and the varying mode still narrow it.
- Dataset Summary: "All keywords" in the keyword list's drop-down shows every header keyword of the group,
  corgidrp's own first, then the rest A–Z. "Only keywords that vary" works with it.
- Launcher: a **corgicam** tile starts the FITS viewer (a separate package) in its own process with the current
  theme; `--tool corgicam`. When it is not installed the tile is hatched and opens the install instructions
  with a link to corgicam's README (`core/corgicam_link.py` finds it without importing it).
- corgicam from every tool window, shown only when corgicam is installed (otherwise nothing changes):
  - Recipe Parser and Dataset Summary: double-click a file to open it. Without corgicam the Parser opens the
    file with the desktop's FITS handler as before. The Parser's Edit menu opens the selected files (Ctrl+D)
    or groups (Ctrl+Shift+D), as does a right-click on a group. The Dataset Summary has an *Open in corgicam*
    button and a right-click menu for the selected group.
  - CalDB Manager: double-click an entry to open it (the FITS header without corgicam; it stays under
    Entry ▸ Show FITS header, Ctrl+I). An *Open in corgicam* button and menu item (Ctrl+D) open the selected
    entries, and a double-click on a "Which file would be used?" result opens the chosen calibration.
  - Status Console: *Open outputs in corgicam* (View menu, Ctrl+D) opens the files the selected recipe
    wrote. When the list would be too long for a command line, it opens the output folder instead.

- CorGI logo in the Launcher's title band, and as the window and dock icon; the Roman
  Coronagraph logo in the band's upper right.
- Recipe Builder: a step setting left as the template placeholder AUTOMATIC (dark_subtraction's
  outputdir in l2a_to_l2b and l1_to_l2b) is now an error, shown in red in the inspector, and
  Save & queue asks first, offering *Use output directory*. corgidrp fills these in only when it
  generates a recipe; queued as they were, dark_subtraction tried to save its synthesized dark in
  a folder named AUTOMATIC and failed. Templates may still contain AUTOMATIC.
- File and folder dialogs remember where you were, per kind of file (FITS data, recipes, output
  folders, calibrations, CPGS XML), shared between windows and saved as soon as you pick
  something. Before, only the Parser, Builder and Dataset Summary remembered, each on its own and
  only when the window closed; the Status Console, CalDB and output pickers always started at
  home or a fixed folder. *Add folder…* also keeps its subfolder switch and pattern.
- Dataset Summary: double-click a group to open a window listing its files (names, or full
  paths), with a Copy button. Double-click no longer expands/collapses; the arrow still does.
- Status Console: aborting a recipe that exits promptly no longer raises "Internal C++ object
  (QProcess) already deleted" four seconds later. The SIGKILL fallback timer now belongs to the
  process and is deleted with it.
- Tests: the mock L1 fixture sets each file's FILENAME header to its real name. corgidrp's
  mocks sometimes gave both files the same FILENAME, which made the Dataset Summary test flaky.
- Recipe Builder: choosing a calibration file opened two nested, frozen chooser windows, and
  closing one could crash Python. The dialog taking focus made the editable combo emit
  editingFinished, which reopened the chooser. It now opens once, only when *Choose file…* is
  picked from the list, and the calibration rows are redrawn after it closes.
- Status Console: the Current recipe progress bar is colored by state: a theme color while
  running (Roman light blue, orange in the other themes), green when done, red when failed or
  aborted. Themes set it with the new optional `progress_run` / `progress_done` palette keys.
- Dataset Summary: *Send group to Recipe Builder* adds the selected group's files to the
  Builder's inputs.
- Recipe Builder: right-clicking a recipe step removes it (or the whole selection, if the step
  is part of it). Ctrl+Z undoes. The old context menu only repeated the buttons below the list.
- Recipe Builder: selecting several steps programmatically (after Duplicate, a move or a drop)
  no longer collapses the selection to the first one.
- Recipe Builder: *Save & queue* fills in AUTOMATIC calibrations from the CalDB first, for each
  split part, as corgidrp's walker does for recipes it generates. Before, they were queued as
  AUTOMATIC and the step failed opening a file named "AUTOMATIC" (unless jit_calib_id was on).
  When the CalDB lacks a required calibration, queueing asks first, as the Parser does.
- Status Console: recipe files queued from the Queue menu, by drag and drop or with `--queue`
  get the same CalDB lookup and missing-calibration question.
- Midnight theme: a calm dark theme without glow or neon.
- CalDB viewer: Remove missing entries button.
- Status Console: unticking "Show only the selected job" restores the combined log.
- Recipe Builder: double-click an argument's description to read it in full.
- Recipe Builder: Start from template… button and dialog (searchable, with a step preview).
- Parser and Builder: split inputs into several recipes by a maximum number of files per
  recipe and/or by header keywords (VISITID, DPAMNAME, ...); all parts queue together.
- Add folder… (Parser and Builder inputs) accepts several folders at once, with an
  include-subfolders switch and a filename pattern.
- Parser: a missing required calibration no longer means no recipe. The group is marked
  *incomplete*, the recipe is made with that calibration left AUTOMATIC (and jit_calib_id on),
  the Builder flags each gap, and queueing asks before including it.
- Dataset Summary window: groups any set of files by the keywords corgidrp branches and
  splits on (presets or your own), folds levels where files agree, shows per-group keyword
  distributions and what varies, and hands groups to the Parser. `--summarize PATH`.
- Header reading is about 25x faster on reduced data: the long RECIPE/RECIPE2/... JSON cards
  keep only the recipe name.
- docs/remote_xpra.md rewritten from a real setup: focal repository recipe, Xpra-Light
  client, start-child by absolute path (no wrapper script), troubleshooting section.

## 0.1.0 — 2026-10-20

First complete version.

- Launcher with live corgidrp configuration and an explicit step-catalog rebuild.
- Recipe Parser: group files the way the walker branches, recommend templates with an
  explanation, populate recipes via autogen_recipe, override, preview, queue.
- Recipe Builder: step catalog with template-informed placement, drag-and-drop steps,
  inspector with arguments/defaults/docstrings, calibration slots with a CalDB chooser,
  pop-out editor for complex values, live validation, save as recipe or user template.
- Status Console: persistent queue with chain dependencies, one runner process per recipe,
  progress from the walker's console output, pause/abort/re-queue, log and traceback.
- Calibration DB viewer: browse/filter, scan, add, remove, and "which file would be chosen".
- Four style themes (Roman, Console, Neon, Homepage '98) and custom themes from TOML.
- Command line: --theme, --tool, --files, --recipe, --queue; `corgidrp_gui.runner` for
  running recipes without the GUI.
