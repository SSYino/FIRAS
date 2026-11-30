#!/usr/bin/env python3
"""Fix the unseeded random generator in utils/weighted_sampling.hpp.

Problem: class `alias` has a member `pcg32 mt;` that is never seeded. A default-constructed
pcg32 always starts from the same fixed state, and the code builds a NEW alias object for every
sampling call, so every call makes exactly the same random choices among the candidate lists.

Fix: replace the member by one shared engine, seeded once from std::random_device.

Usage (from the repository root):
    python3 patch_alias.py              # patches utils/weighted_sampling.hpp, keeps a .orig backup
    python3 patch_alias.py --revert     # restores the backup
"""
import os
import shutil
import sys

PATH = "utils/weighted_sampling.hpp"
BACKUP = PATH + ".orig"

OLD_MEMBER = "    pcg32 mt;\n"
NEW_MEMBER = """    // PATCH: one shared engine, seeded once from std::random_device.
    // (A default-constructed pcg32 always starts from the same fixed state, and a new
    // alias object is built for every sampling call.)
    static pcg32 &engine()
    {
        static std::random_device rd;
        static pcg32 gen((static_cast<uint64_t>(rd()) << 32) | rd());
        return gen;
    }
"""
OLD_USES = [
    ("const unsigned int idx = rnd_idx(mt);", "const unsigned int idx = rnd_idx(engine());"),
    ("if (array[idx] > rnd_ths(mt)) return idx;", "if (array[idx] > rnd_ths(engine())) return idx;"),
]


def main():
    if "--revert" in sys.argv:
        if not os.path.exists(BACKUP):
            sys.exit("no backup found: " + BACKUP)
        shutil.copyfile(BACKUP, PATH)
        print("restored", PATH)
        return
    if not os.path.exists(PATH):
        sys.exit("run this from the repository root (cannot find %s)" % PATH)
    raw = open(PATH, newline="").read()
    crlf = "\r\n" in raw
    text = raw.replace("\r\n", "\n")
    if "static pcg32 &engine()" in text:
        print("already patched:", PATH)
        return
    if text.count(OLD_MEMBER) != 1 or any(text.count(o) != 1 for o, _ in OLD_USES):
        sys.exit("the file does not look like the expected original; not patched")
    if not os.path.exists(BACKUP):
        shutil.copyfile(PATH, BACKUP)
    text = text.replace(OLD_MEMBER, NEW_MEMBER)
    for o, n in OLD_USES:
        text = text.replace(o, n)
    if crlf:
        text = text.replace("\n", "\r\n")
    open(PATH, "w", newline="").write(text)
    print("patched", PATH, "(backup:", BACKUP + ")")


if __name__ == "__main__":
    main()
