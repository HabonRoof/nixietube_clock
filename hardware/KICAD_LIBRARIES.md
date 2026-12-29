# Shared KiCad libraries

All six hardware project directories have project-specific `sym-lib-table` and
`fp-lib-table` files pointing to the independent repository:
[HabonRoof/habonroof_kicad_library](https://github.com/HabonRoof/habonroof_kicad_library).
The two repositories must be siblings:

```text
Projects/
├── nixietube_clock/
│   └── hardware/
└── habonroof_kicad_library/
    ├── habonroof_kicad_library/
    └── KiCad_Library/
```

## Initial setup

Install Git LFS, then run from the `nixietube_clock` repository root (clone only
if the sibling library checkout does not already exist):

```sh
git clone https://github.com/HabonRoof/habonroof_kicad_library.git ../habonroof_kicad_library
git -C ../habonroof_kicad_library lfs install --local
git -C ../habonroof_kicad_library lfs pull
```

Open each `.kicad_pro` through KiCad 9 or later. The tables use
`${KIPRJMOD}/../../../habonroof_kicad_library`, so no user-specific absolute
paths or global library-table edits are needed. Project tables override the
same nicknames in the global tables, including older OneDrive paths. Restart
an already-open project to reload its library tables. Standard KiCad libraries
and 3D models still come from the installed KiCad library package.

## Maintain one copy

### Replace old OneDrive entries in global settings

The project tables already select the GitHub checkout. To also use it in the
standalone Symbol Editor / Footprint Editor and other projects, replace the
matching global library entries. On this Mac, both global tables have been
migrated, including the schematic symbol libraries and legacy aliases.

Close KiCad before repeating the migration on another machine. Preview first:

```sh
python3 scripts/configure_kicad_libraries.py --config-dir "$HOME/Library/Preferences/kicad/9.0"
python3 scripts/configure_kicad_libraries.py --config-dir "$HOME/Library/Preferences/kicad/9.0" --apply
```

For KiCad 10 or another OS, pass its existing configuration directory instead.
The script uses this project's tables as the source of truth, validates the
local checkout paths, preserves unrelated/standard libraries, and backs up
the original tables under `library-path-backups/` inside that configuration
directory. Reopen KiCad after applying the change. The old OneDrive files are
not deleted. KiCad reads local files; GitHub supplies updates through Git.

### Edit and synchronize

Edit symbols and footprints in the sibling library checkout, then commit and
push those edits **in that repository**. Changes are immediately available to
these projects when KiCad reloads the library. On another computer, update it:

```sh
git -C ../habonroof_kicad_library pull --ff-only
git -C ../habonroof_kicad_library lfs pull
```

The clock repository contains only references. It has no library submodule or
copied assets, and does not pin a library commit: pulling the clock repository
does not pull the library repository. Keep library work committed before
pulling updates.

Existing schematic symbols and placed PCB footprints are embedded snapshots.
Editing a library does not silently alter an existing circuit or layout; use
KiCad's **Update Symbols from Library** / **Update Footprints from Library** and
review the changes when you want to apply them.

## Compatibility nicknames

| Project nickname | Shared library location |
| --- | --- |
| Symbol `Johnson_Symbol_Lib`, `Johnson` | `habonroof_kicad_library/Johnson_Symbol_Lib.kicad_sym` |
| Symbol `nixies-us`, `nixies_us` | `habonroof_kicad_library/Eagle-and-KiCAD-Nixie-Libs-master/nixies-us.kicad_sym` |
| Footprint `habonroof_kicad_library` | `habonroof_kicad_library/footprints.pretty` |
| Footprint `KiCad_Library`, `johnson` | `KiCad_Library/footprints.pretty` |
| Footprint `mynixies`, `nixiemisc`, `nixies-us` | Matching converted `.pretty` directories under `KiCad_Library/Eagle-and-KiCAD-Nixie-Libs-master/` |

The remaining custom symbol nicknames retain their original names. `Johnson`
and `Johnson_Symbol_Lib` reference the same file, so there is no duplicate to
maintain. `DFPlayer_Mini` was recovered from the existing main-board schematic
and added to that shared symbol library.

Known source-library limitation: `LED_5730.wrl` is missing; this configuration
does not supply that model. All STEP/VRML files remain managed by LFS in the
library repository.

## U8 / L2 centered origins

Both `main_board` and `main_board_v092` use the centered U8 and L2 origins from
library commit `9bf6cd2`. Their board placements were compensated for the
changed origins, preserving every pad's absolute position, size, orientation,
layer set, and net. Routing and other board objects were not changed.

| Reference | Compensated board origin (mm) | Board side / rotation |
| --- | --- | --- |
| U8 | `(157.97, 128.862949)` | Back / 0 degrees |
| L2 | `(160.85, 128.8)` | Back / 90 degrees |

These are the positions at the time of this correction, not coordinates to
reapply after future placement edits. KiCad 9.0.7 validated all 694 pads on
`main_board` and 720 pads on `main_board_v092`. DRC findings were unchanged
(59 and 70 respectively), with zero unconnected items on either board. This
is a no-regression check, not a claim that the boards have no existing DRC
findings.

KiCad documents project-table precedence and path variables in the
[Schematic Editor manual](https://docs.kicad.org/9.0/en/eeschema/eeschema.html).
