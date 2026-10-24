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
    for relative, pin in (("gcnllr", PROFILE["framework_commit"]), ("third_party/tww", PROFILE["annotation_commit"])):
        checked_checkout(ROOT / relative, pin)
        entry = subprocess.check_output(["git", "ls-files", "--stage", "--", relative], cwd=ROOT, text=True).split()
        if entry[:2] != ["160000", pin]:
            failures.append(f"Staged gitlink differs from declared pin: {relative}")
        if not (ROOT / relative / "LICENSE").is_file():
            failures.append(f"Missing dependency license: {relative}")
    if failures:
        raise SystemExit("Source audit failed:\n" + "\n".join(failures))
    print(f"Source audit passed: {len([p for p in staged if p])} staged entries; clean pinned dependencies")


if __name__ == "__main__":
    main()
