#!/usr/bin/env python3
"""Point KiCad's global custom libraries at the sibling GitHub checkout."""

import argparse
from datetime import datetime
from pathlib import Path
import re
import shutil


def entries(text):
    """Read complete library entries, respecting quoted parentheses."""
    for match in re.finditer(r"\(lib(?=\s)", text):
        depth, quoted, escaped = 0, False, False
        for end in range(match.start(), len(text)):
            char = text[end]
            if quoted:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    quoted = False
            elif char == '"':
                quoted = True
            elif char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0:
                    block = text[match.start():end + 1]
                    name = re.search(r'\(name\s+"([^"]+)"\)', block)
                    if name is None:
                        raise ValueError("Library entry has no name")
                    yield name[1], match.start(), end + 1, block
                    break
        else:
            raise ValueError("Unclosed library entry")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config-dir", type=Path, required=True,
                        help="Existing KiCad 9/10 configuration directory")
    parser.add_argument("--apply", action="store_true",
                        help="Back up and update the global library tables")
    args = parser.parse_args()
    project = Path(__file__).resolve().parents[1] / "hardware/main_board"
    plans = []
    for filename in ("sym-lib-table", "fp-lib-table"):
        desired = {}
        for name, _, _, block in entries((project / filename).read_text()):
            uri = re.search(r'\(uri\s+"([^"]+)"\)', block)
            path = Path(uri[1].replace("${KIPRJMOD}", str(project))).resolve()
            if not path.exists():
                raise FileNotFoundError(f"Clone the sibling library repository first: {path}")
            escaped = str(path).replace("\\", "\\\\").replace('"', '\\"')
            desired[name] = block[:uri.start(1)] + escaped + block[uri.end(1):]
        target = args.config_dir.expanduser() / filename
        original = target.read_text()
        updated, seen = original, set()
        for name, start, end, _ in reversed(list(entries(original))):
            if name in desired:
                updated = updated[:start] + desired[name] + updated[end:]
                seen.add(name)
        missing = [block for name, block in desired.items() if name not in seen]
        if missing:
            closing = updated.rfind(")")
            if closing < 0:
                raise ValueError(f"Invalid library table: {target}")
            updated = updated[:closing] + "\n".join("  " + b for b in missing) + "\n" + updated[closing:]
        if updated != original:
            plans.append((target, updated))
        print(f"{filename}: {len(desired)} custom libraries; "
              f"{'update needed' if updated != original else 'already configured'}")
    if not args.apply:
        print("Preview only. Add --apply to back up and update both tables.")
        return
    if plans:
        backup = args.config_dir.expanduser() / "library-path-backups" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        backup.mkdir(parents=True)
        for target, _ in plans:
            shutil.copy2(target, backup / target.name)
        for target, updated in plans:
            target.write_text(updated)
        print(f"Updated tables. Backup: {backup}")
    print("Reopen KiCad to reload library settings.")


if __name__ == "__main__":
    main()
