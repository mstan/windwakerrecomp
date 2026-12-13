# SPDX-License-Identifier: MIT
"""Check the staged source manifest and dependency pins before publication."""
from pathlib import Path
import subprocess
from annotations import PROFILE, ROOT, checked_checkout


def main():
    forbidden = {".iso", ".gcm", ".rvz", ".dol", ".rel", ".bin", ".raw", ".gci",
                 ".sav", ".gcnsnap", ".gpr", ".exe", ".dll", ".obj", ".o", ".pdb"}
    staged = subprocess.check_output(["git", "ls-files", "--cached", "-z"], cwd=ROOT).decode().split("\0")
    failures = [p for p in staged if p and (Path(p).suffix.lower() in forbidden or
                ".rep/" in p or p.startswith(("work/", "build/", "media/", "annotations/generated/")))]
    # The engine pin is its staged gitlink (build receipts record the commit
    # actually compiled); the annotation pin is also declared in title.json.
    for relative, pin in (("gcnllr", None), ("third_party/tww", PROFILE["annotation_commit"])):
        entry = subprocess.check_output(["git", "ls-files", "--stage", "--", relative], cwd=ROOT, text=True).split()
        if entry[:1] != ["160000"] or (pin is not None and entry[1] != pin):
            failures.append(f"Staged gitlink differs from declared pin: {relative}")
            continue
        checked_checkout(ROOT / relative, entry[1])
        if not (ROOT / relative / "LICENSE").is_file():
            failures.append(f"Missing dependency license: {relative}")
    if failures:
        raise SystemExit("Source audit failed:\n" + "\n".join(failures))
    print(f"Source audit passed: {len([p for p in staged if p])} staged entries; clean pinned dependencies")


if __name__ == "__main__":
    main()
