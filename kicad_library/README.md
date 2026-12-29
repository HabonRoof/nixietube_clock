# KiCad user libraries

Imported from the current user's OneDrive `habonroof_kicad_library` and
`KiCad_Library` folders. The two sources remain separate because identically
named assets can differ. Original source folders are unchanged.

## Formats and Git storage

- Symbols (`.kicad_sym`) and footprints (`.pretty/*.kicad_mod`) are saved by
  KiCad 9.0.7 in its native format and stored in ordinary Git.
- Legacy KiCad `.mod` footprint libraries are converted to `.pretty` libraries.
  Legacy `.lib` symbol libraries are converted only when there is no existing
  `.kicad_sym` counterpart; the modern counterpart takes precedence.
- STEP and VRML 3D models (`.step`, `.stp`, `.wrl`) are stored with Git LFS.
  These are model interchange formats usable by KiCad, not EDA library formats.
- Eagle/other EDA files, AutoCAD drawings, archives, backups, presentation files,
  and nested Git metadata are excluded. Model attribution files are retained.
- Standalone footprints are grouped into `footprints.pretty` under their original
  directory. KiCad 9 conversion was verified locally; KiCad 10 was not tested.

## Checkout

Install Git LFS before cloning. For an existing checkout:

```sh
git lfs install --local
git lfs pull
```

LFS objects are uploaded by the pre-push hook when commits are pushed. The import
itself does not publish files or rewrite repository history. Identical model
contents share LFS objects even when retained at multiple paths.

## KiCad configuration

This import does not change the user's global library tables or the hardware
projects' library tables. To use this copy, register the desired `.kicad_sym`
files and `.pretty` directories in KiCad's Manage Symbol/Footprint Libraries.
Keep the original library nicknames used by existing designs. In particular,
`habonroof_kicad_library` and `KiCad_Library` point to their respective
`footprints.pretty` directories; the legacy `mynixies`, `nixiemisc`, and
`nixies-us` footprint nicknames now point to converted `.pretty` directories
inside `Eagle-and-KiCAD-Nixie-Libs-master`.

See `import-report.json` for source counts and conversions, and
`validation-report.json` for final format counts and unresolved 3D references.

## Import validation

The imported copy contains 13 symbol libraries, 787 footprints, and 4,002 model
files. Every model was SHA-256 compared with its source. The models occupy
1,577,159,934 bytes at their retained paths; their 1,980 unique contents total
784,758,403 bytes before any server-side accounting.

375 footprint files used the legacy `${KISYS3DMOD}` variable; these references
now use `${KICAD9_3DMODEL_DIR}` and resolve against the installed KiCad 9 standard
3D model directory. Keep that variable configured when using a different KiCad
installation.

Known issue: both copies of `LED_5730` reference
`${KIPRJMOD}/lib/3d/LED_5730.wrl`, which is absent from the source libraries and
this project. The footprints remain usable, but that model cannot be displayed
until the missing file is supplied or its model reference is replaced.
