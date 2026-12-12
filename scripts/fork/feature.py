#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
# fork: fork_tooling. Start a new Brew feature, or list everything that belongs to one.
# See AGENTS.md › New feature / Remove a feature.
#
#   python3 scripts/fork/feature.py new hr_<name> "<Brew Features name>" "<one-line summary>"
#       Creates scripts/startup/hr_<name>/__init__.py (gated), docs/features/hr_<name>.md from
#       the template, and the rows in registry.py, GLOSSARY.md and UPSTREAM.md › Local changes.
#   python3 scripts/fork/feature.py files <id>
#       Everything "remove <feature>" has to touch: its package and own files, every upstream
#       file with its markers, the shared rows, the features that use it, and its commits.
#   python3 scripts/fork/feature.py checklist <id>
#       The same as a markdown checklist for the end of the feature doc's Remove section.

import datetime
import os
import re
import subprocess
import sys
import textwrap

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_features as cf  # noqa: E402

ROOT = cf.ROOT
SHARED_ROWS = ("scripts/startup/hr_features/registry.py", "GLOSSARY.md",
               "UPSTREAM.md › Local changes")

INIT = '''# SPDX-License-Identifier: GPL-2.0-or-later
# fork: {id}. {summary} See docs/features/{id}.md.

import bpy

import hr_features

_classes = ()


def _register():
    for cls in _classes:
        bpy.utils.register_class(cls)


def _unregister():
    for cls in reversed(_classes):
        if "bl_rna" in cls.__dict__:
            bpy.utils.unregister_class(cls)


register, unregister = hr_features.gate("{id}", _register, _unregister)
'''


def write(rel, text):
    path = os.path.join(ROOT, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def insert_after_last(rel, pattern, line):
    """Put line after the last line matching pattern (a table's last row)."""
    text = cf.read(rel)
    lines = text.split("\n")
    last = max(i for i, l in enumerate(lines) if re.match(pattern, l))
    lines.insert(last + 1, line)
    write(rel, "\n".join(lines))


def new(fid, name, summary):
    if not re.fullmatch(r"hr_[a-z0-9_]+", fid):
        sys.exit("id must be hr_<name> (lower case, digits, _)")
    reg = cf.load_registry()
    if fid in reg.BY_ID or os.path.exists(os.path.join(cf.STARTUP, fid)):
        sys.exit("{} already exists".format(fid))
    if any(f.name == name for f in reg.FEATURES):
        sys.exit("name '{}' is already used".format(name))

    write("scripts/startup/{}/__init__.py".format(fid), INIT.format(id=fid, summary=summary))

    doc = cf.read("docs/features/_template.md")
    doc = doc.replace("<UI name>", name).replace("<id>", fid)
    doc = doc.replace("YYYY-MM-DD", datetime.date.today().isoformat())
    doc = doc.replace("`scripts/startup/{}/` (or \"none\")".format(fid),
                      "`scripts/startup/{}/`".format(fid))
    doc = doc.replace("{} (or \"always on\" and why)".format(name), name)
    doc = doc.replace("other features whose code it needs (same ids as `uses` in `registry.py`), or\n"
                      "  \"nothing\"", "nothing")
    write(reg.doc_path(fid), doc)

    rel = "scripts/startup/hr_features/registry.py"
    text = cf.read(rel)
    row = '    Feature("{}", "{}", True, "{}",\n            "{}"),\n'.format(
        fid, name, fid, summary.replace('"', '\\"'))
    text = text.replace("\n)\n\nBY_ID", "\n" + row + ")\n\nBY_ID", 1)
    write(rel, text)

    insert_after_last("GLOSSARY.md", r"\| .* \| `hr_\w+` \| `scripts/startup/hr_",
                      "| {} | `{}` | `scripts/startup/{}/` | {} |".format(name, fid, fid, summary))
    insert_after_last("UPSTREAM.md", r"\| .* \| `hr_\w+` \| ",
                      "| {} | `{}` | none |".format(name, fid))
    with open(os.path.join(ROOT, reg.doc_path(fid)), "a", encoding="utf-8", newline="\n") as f:
        f.write("\n" + _checklist_text(fid))
    print("Created {}. Next: fill in docs/features/{}.md, then run "
          "python3 scripts/fork/check_features.py".format(fid, fid))


def files(fid):
    c = cf.collect(fid)
    f = c["feature"]
    print("# {} (`{}`): everything to touch to remove it\n".format(f.name, fid))
    print("Own files (delete):")
    for path in c["own"] + [c["doc"]]:
        print("  " + path)
    print("\nUpstream files (undo every 'fork: {}' edit):".format(fid))
    for path, lines in sorted(c["upstream"].items()):
        print("  {} (lines {})".format(path, ", ".join(map(str, lines))))
    if not c["upstream"]:
        print("  none")
    print("\nShared rows (remove): " + ", ".join(SHARED_ROWS))
    print("Log the removal in: " + cf.REMOVED_DOC)
    print("\nUsed by: " + (", ".join("{} ({})".format(u.name, u.id) for u in c["users"])
                           or "nothing") + "  (see the doc's Remove section)")
    print("\nCommits:")
    for line in c["commits"] or ["none with trailer"]:
        print("  " + line)
    if c["older"]:
        print("  older (listed in the doc): " + " ".join(c["older"]))


def checklist(fid):
    print(_checklist_text(fid), end="")


def _checklist_text(fid):
    """The Remove checklist for the feature doc (markdown), from what the repository holds."""
    c = cf.collect(fid, cf.load_registry())
    q = lambda paths: ", ".join("`{}`".format(p) for p in paths)  # noqa: E731
    out = ["Checklist (`python3 scripts/fork/feature.py files {}` lists the same):".format(fid),
           "- [ ] Delete own files: {}.".format(q(c["own"] + [c["doc"]]))]
    if c["upstream"]:
        out.append("- [ ] Undo every `fork: {}` edit in: {}.".format(fid, q(sorted(c["upstream"]))))
    out.append("- [ ] Remove its rows in `scripts/startup/hr_features/registry.py`, `GLOSSARY.md` "
               "and `UPSTREAM.md` › Local changes.")
    if c["users"]:
        out.append("- [ ] Features that use it ({}): follow the notes above.".format(
            q(u.id for u in c["users"])))
    extra = ""
    other = [p for p in c["own"] if not p.startswith("scripts/startup/hr_")]
    if other:
        extra += "; name the deleted files {}".format(q(other))
    if c["older"]:
        extra += "; list the commits without trailer {}".format(q(c["older"]))
    out.append("- [ ] Add a row to `docs/features/_removed.md` (`{}` in backticks, date, why{}), "
               "commit, then run `python3 scripts/fork/check_features.py`.".format(fid, extra))
    return "".join(textwrap.fill(line, 100, subsequent_indent="  ", break_long_words=False,
                                 break_on_hyphens=False) + "\n" for line in out)


def main():
    args = sys.argv[1:]
    if len(args) == 4 and args[0] == "new":
        new(*args[1:])
    elif len(args) == 2 and args[0] == "files":
        files(args[1])
    elif len(args) == 2 and args[0] == "checklist":
        checklist(args[1])
    else:
        sys.exit("usage: feature.py new <id> \"<Name>\" \"<summary>\" | feature.py files|checklist <id>")


if __name__ == "__main__":
    main()
