#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
# fork: fork_tooling. Checks that every feature of Magnus's Blender is registered and documented,
# so the AI can find, debug and remove one feature at a time. See AGENTS.md › Features.
# Usage: python3 scripts/fork/check_features.py [--hook]
# --hook: for the Claude Code Stop hook (problems go to stderr, exit code 2).

import importlib.util
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
STARTUP = os.path.join(ROOT, "scripts", "startup")
HEADINGS = ("## What", "## Why", "## Files", "## Commits", "## Debug", "## On sync", "## Remove")
# Files of our own that may contain "fork:" without being upstream edits.
OWN_PREFIXES = ("scripts/startup/hr_", "scripts/fork/", "docs/", ".claude/")
# Features Magnus decided must always run (docs/decisions/0002). Any other feature needs a switch.
ALWAYS_ON = {"fork_tooling", "hr_features", "hr_update"}
# Settings live in the feature's Brew Features row (draw_settings), never in their own
# Preferences panel (docs/decisions/0003).
PREFS_UI = re.compile(r"bl_space_type\s*=\s*['\"]PREFERENCES['\"]|\bAddonPreferences\b"
                      r"|\bUSERPREF_\w+\.(?:append|prepend)\(")
# Log of removed features: their ids stay valid in old commits' 'Feature:' trailers.
REMOVED_DOC = "docs/features/_removed.md"
OWN_FILES = {"FORK.md", "UPSTREAM.md", "AGENTS.md", "CLAUDE.md", "GLOSSARY.md", ".lfsconfig"}


def load_registry():
    path = os.path.join(STARTUP, "hr_features", "registry.py")
    spec = importlib.util.spec_from_file_location("hr_features_registry", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def read(rel):
    try:
        with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


MARKER = re.compile(r"(?:#|\*) fork:\s*(?:end\s+)?([A-Za-z0-9_]*)")
# Commits that bring in an upstream release (UPSTREAM.md › How to sync) have this in their subject.
SYNC_SUBJECT = "from the official release"


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout


def is_own(path):
    return path in OWN_FILES or path.startswith(OWN_PREFIXES)


def marker_files():
    out = git("grep", "-l", "-E", r"(# fork:|\* fork:)", "--", ".")
    return [p for p in out.splitlines() if not is_own(p)]


def touched_upstream_files(own_too=False):
    """Files outside our own folders that one of our commits added, changed or deleted
    (with own_too: also our own files).

    Our commits are every commit except the root and the release syncs (SYNC_SUBJECT), so this
    stays right after upstream syncs without needing the upstream tags. Returns None when the
    history is not available (shallow clone)."""
    if git("rev-parse", "--is-shallow-repository").strip() == "true":
        return None
    out = git("log", "--no-merges", "--name-only", "--format=%x01%P%x02%s", "HEAD")
    files = set()
    for commit in out.split("\x01")[1:]:
        head, _, names = commit.partition("\n")
        parents, _, subject = head.partition("\x02")
        if not parents.strip() or SYNC_SUBJECT in subject:
            continue
        files.update(n for n in names.splitlines() if n and (own_too or not is_own(n)))
    return files


def own_commits():
    """(short hash, body) of every commit except the root and the release syncs."""
    out = git("log", "--no-merges", "--format=%x01%H %P%x02%s%x02%B", "HEAD")
    commits = []
    for entry in out.split("\x01")[1:]:
        head, subject, body = (entry.split("\x02", 2) + ["", ""])[:3]
        if len(head.split()) < 2 or SYNC_SUBJECT in subject:
            continue
        commits.append((head.split()[0][:8], body))
    return commits


def section(doc, heading):
    """The text under '## <heading>' up to the next '## ' heading."""
    m = re.search(r"^## {}\s*$(.*?)(?=^## |\Z)".format(re.escape(heading)), doc, re.M | re.S)
    return m.group(1) if m else ""


def short_paths(path):
    """The ways a doc may name a file: full path, or without 'source/blender/'."""
    names = {path}
    if path.startswith("source/blender/"):
        names.add(path[len("source/blender/"):])
    return names


def names_file(text, path):
    """True if text names path (any form of short_paths) or a folder it is in ('dir/')."""
    if any(n in text for n in short_paths(path)):
        return True
    parts = path.split("/")
    return any("`{}/`".format("/".join(parts[:i])) in text for i in range(1, len(parts)))


def release_commits():
    """The root commit and the upstream release syncs."""
    out = git("log", "--format=%H %P%x02%s", "HEAD")
    return [line.split(" ", 1)[0] for line in out.splitlines()
            if SYNC_SUBJECT in line.partition("\x02")[2] or not line.split("\x02")[0].split()[1:]]


def back_to_upstream(path):
    """True if the file is the same as in a release commit (a removed feature restored it)."""
    head = git("rev-parse", "HEAD:" + path).strip()
    return any(git("rev-parse", "{}:{}".format(c, path)).strip() == head for c in release_commits())


def commits_touching(path):
    release = set(release_commits())
    out = git("log", "--format=%H %h", "--", path).split("\n")
    return [line.split()[1] for line in out if line and line.split()[0] not in release][:3]


def in_release(path):
    """True if the file exists in the root commit (an upstream file, not one we added)."""
    root = release_commits()[-1]
    return subprocess.run(["git", "cat-file", "-e", "{}:{}".format(root, path)], cwd=ROOT,
                          capture_output=True).returncode == 0


def collect(fid, reg=None):
    """What belongs to a feature: own files, upstream files with marker lines, users, commits."""
    reg = reg or load_registry()
    f = reg.BY_ID.get(fid)
    if f is None:
        sys.exit("unknown feature '{}' (see scripts/startup/hr_features/registry.py)".format(
            fid))
    doc = read(reg.doc_path(fid)) or ""
    own_text = doc.partition("## What")[0] + section(doc, "Files")
    own = ["scripts/startup/{}/".format(f.package)] if f.package else []
    packages = ["scripts/startup/{}/".format(o.package) for o in reg.FEATURES
                if o.package and o.id != fid]
    upstream = {}
    marked = git("grep", "-l", "-E", r"(# fork:|\* fork:) *{}\b".format(fid), "--", ".")
    for path in marked.splitlines():
        if path.startswith("docs/") or path in OWN_FILES or (own and path.startswith(own[0])):
            continue
        n = [i for i, l in enumerate((read(path) or "").splitlines(), 1)
             if any(m.group(1) == fid for m in MARKER.finditer(l))]
        if n and (in_release(path) or any(path.startswith(p) for p in packages)):
            upstream[path] = n
        elif n:
            own.append(path)
    for path in sorted(touched_upstream_files(own_too=True) or ()):
        if path in own or path in upstream or path.startswith("docs/") or path in OWN_FILES \
                or any(path.startswith(o) for o in own + packages if o.endswith("/")) \
                or not os.path.exists(os.path.join(ROOT, path)):
            continue
        # Only files we added are own files; an upstream file named in Files (a hook another
        # feature owns, e.g. bl_ui/space_node.py) must never be listed for deletion.
        if names_file(own_text, path) and not in_release(path):
            own.append(path)
    log = subprocess.run(["git", "log", "--format=%h %s", "--grep", "Feature: " + fid],
                         cwd=ROOT, capture_output=True, text=True).stdout.splitlines()
    older = sorted(set(re.findall(r"`([0-9a-f]{8})`", section(doc, "Commits"))))
    return dict(feature=f, doc=reg.doc_path(fid), own=sorted(set(own)), upstream=upstream,
                users=reg.used_by(fid), commits=log, older=older)


def check():
    reg = load_registry()
    problems = []
    ids = {f.id for f in reg.FEATURES}
    docs = {}

    for f in reg.FEATURES:
        doc = read(reg.doc_path(f.id))
        if doc is None:
            problems.append("{}: missing {}".format(f.id, reg.doc_path(f.id)))
            continue
        docs[f.id] = doc
        for h in HEADINGS:
            if not re.search("^" + re.escape(h) + r"\s*$", doc, re.M):
                problems.append("{}: {} has no '{}' section".format(f.id, reg.doc_path(f.id), h))
        if not f.switch and f.id not in ALWAYS_ON:
            problems.append("{}: switch=False in registry.py; every feature must be switchable "
                            "unless Magnus decides otherwise (docs/decisions/0002)".format(f.id))
        if f.switch and not re.search(r"^- Switch off:", doc, re.M):
            problems.append("{}: {} › Debug needs a '- Switch off:' line saying what stays "
                            "active (C++) when the switch is off".format(f.id, reg.doc_path(f.id)))
        if f.package and f.id != "hr_features":
            pkg = os.path.join(STARTUP, f.package)
            for dirpath, _dirs, files in os.walk(pkg):
                for name in files:
                    if not name.endswith(".py"):
                        continue
                    path = os.path.join(dirpath, name)
                    with open(path, encoding="utf-8") as fh:
                        for n, line in enumerate(fh, 1):
                            if PREFS_UI.search(line):
                                problems.append(
                                    "{}:{}: settings go in the feature's Brew Features row "
                                    "(gate(..., draw_settings=...)), not in Preferences".format(
                                        os.path.relpath(path, ROOT), n))
        if f.package:
            init = read("scripts/startup/{}/__init__.py".format(f.package))
            if init is None:
                problems.append("{}: package scripts/startup/{} not found".format(f.id, f.package))
            elif f.switch and 'hr_features.gate("{}"'.format(f.id) not in init:
                problems.append("{}: __init__.py must end with register, unregister = "
                                "hr_features.gate(\"{}\", _register, _unregister)".format(f.id, f.id))

    packages = {f.package for f in reg.FEATURES if f.package}
    for name in sorted(os.listdir(STARTUP)):
        if name.startswith("hr_") and os.path.isdir(os.path.join(STARTUP, name)) \
                and name not in packages \
                and set(os.listdir(os.path.join(STARTUP, name))) - {"__pycache__"}:
            problems.append("scripts/startup/{}: not in hr_features/registry.py".format(name))

    for name in sorted(os.listdir(os.path.join(ROOT, "docs", "features"))):
        stem = name[:-3] if name.endswith(".md") else name
        if not stem.startswith("_") and stem not in ids:
            problems.append("docs/features/{}: no feature with this id in registry.py".format(name))

    # Every marker in an upstream file names a registered feature, and that feature's doc names
    # the file.
    marked = marker_files()
    for path in marked:
        text = read(path) or ""
        used = set()
        for n, line in enumerate(text.splitlines(), 1):
            for m in MARKER.finditer(line):
                if m.group(1) not in ids:
                    problems.append("{}:{}: marker must be 'fork: <id>' with an id from "
                                    "registry.py, found 'fork: {}'".format(path, n, m.group(1)))
                else:
                    used.add(m.group(1))
        for fid in sorted(used):
            if fid in docs and not names_file(section(docs[fid], "Files"), path):
                problems.append("{}: has 'fork: {}' markers but {} does not name it under "
                                "Files".format(path, fid, reg.doc_path(fid)))

    # Markers in our own packages name a feature too (the file's first-line '# fork: <id>.').
    own_marked = git("grep", "-n", "-E", r"(# fork:|\* fork:)", "--", "scripts/startup/hr_*")
    for line in own_marked.splitlines():
        path, n, text = line.split(":", 2)
        for m in MARKER.finditer(text):
            if m.group(1) not in ids:
                problems.append("{}:{}: marker must be 'fork: <id>' with an id from registry.py, "
                                "found 'fork: {}'".format(path, n, m.group(1)))

    # Every upstream file our commits changed carries a marker (or was deleted and is documented).
    touched = touched_upstream_files()
    if touched is None:
        problems.append("shallow clone: cannot check for unmarked upstream edits "
                        "(git fetch --unshallow)")
        touched = set()
    # A removed feature's own files are named in its _removed.md row.
    all_docs = "\n".join(docs.values()) + "\n" + (read(REMOVED_DOC) or "")
    marked = set(marked)
    for path in sorted(touched - marked):
        if not os.path.exists(os.path.join(ROOT, path)):
            if path not in all_docs:
                problems.append("{}: deleted by our commits but no feature doc names it".format(path))
        elif not back_to_upstream(path):
            problems.append("{}: changed by our commits ({}) but has no 'fork: <id>' marker".format(
                path, ", ".join(commits_touching(path))))

    # The name Magnus sees in Brew Features is the doc title and the glossary's UI name, so
    # "remove <name>" leads to exactly one feature.
    glossary = read("GLOSSARY.md") or ""
    for f in reg.FEATURES:
        if f.id in docs and docs[f.id].splitlines()[:1] != ["# {} (`{}`)".format(f.name, f.id)]:
            problems.append("{}: first line must be '# {} (`{}`)' (name from registry.py)".format(
                reg.doc_path(f.id), f.name, f.id))
        rows = re.findall(r"^\|\s*([^|]*?)\s*\|\s*`{}`\s*\|".format(re.escape(f.id)), glossary, re.M)
        if rows and f.name not in rows:
            problems.append("GLOSSARY.md: row for `{}` must have UI name '{}' (registry.py), "
                            "found '{}'".format(f.id, f.name, rows[0]))

    # Dependencies between features (registry.py `uses`) match the docs, so removing one feature
    # shows which others need its code.
    for f in reg.FEATURES:
        for used in f.uses:
            if used not in ids or used == f.id:
                problems.append("{}: uses unknown feature '{}' (registry.py)".format(f.id, used))
                continue
            remove = docs.get(used, "").partition("## Remove")[2]
            if "`{}`".format(f.id) not in remove and f.id not in remove:
                problems.append("{}: its Remove section must say what happens to `{}`, which uses "
                                "it".format(reg.doc_path(used), f.id))
        m = re.search(r"^- Depends on:(.*(?:\n  .*)*)", docs.get(f.id, ""), re.M)
        named = set(re.findall(r"`(hr_\w+|fork_tooling)`", m.group(1))) if m else set()
        named.discard("hr_features")  # every switchable feature depends on it
        if named != set(f.uses):
            problems.append("{}: '- Depends on:' names {} but registry.py uses={}".format(
                reg.doc_path(f.id), sorted(named) or "nothing", sorted(f.uses) or "()"))

    # Files: every file our commits added or changed (that still exists) is named in a feature
    # doc's header or Files section (or lies in a feature's package), so "remove <feature>"
    # finds every file. Shared files (FORK.md, AGENTS.md, ...) and docs/ are Fork Tooling's.
    removed = read(REMOVED_DOC) or ""

    # A doc's header and Files name only files that exist (a removed feature's or a moved file
    # left behind in another doc misleads the next "remove").
    for f in reg.FEATURES:
        doc = docs.get(f.id, "")
        text = doc.partition("## What")[0] + section(doc, "Files")
        pkg = "scripts/startup/{}/".format(f.package) if f.package else ""
        for tok in re.findall(r"`([^`\s<>*%]+)`", text):
            if "/" not in tok or not re.search(r"\.[A-Za-z]{1,4}$|/$", tok):
                continue
            if not any(os.path.exists(os.path.join(ROOT, p + tok))
                       for p in ("", "source/blender/", pkg)):
                problems.append("{}: names `{}` under Files, but it does not exist".format(
                    reg.doc_path(f.id), tok))
    files_text = "\n".join(d.partition("## What")[0] + section(d, "Files") for d in docs.values())
    if touched is not None:
        for path in sorted(touched_upstream_files(own_too=True)):
            if path in OWN_FILES or path.startswith("docs/") \
                    or not os.path.exists(os.path.join(ROOT, path)) or back_to_upstream(path):
                continue
            if not names_file(files_text, path):
                problems.append("{}: changed by our commits ({}) but no feature doc names it under "
                                "Files".format(path, ", ".join(commits_touching(path))))

    # Commits: every commit says which feature it belongs to (trailer 'Feature: <id>'), or an
    # older commit without trailer is listed by short hash in a doc's Commits section.
    commits_text = "\n".join(section(d, "Commits") for d in docs.values()) + removed
    for short, body in own_commits():
        trailers = re.findall(r"^Feature:\s*(\S+)", body, re.M)
        for fid in trailers:
            if fid not in ids and "`{}`".format(fid) not in removed:
                problems.append("commit {}: 'Feature: {}' is not in registry.py or {}".format(
                    short, fid, REMOVED_DOC))
        if not trailers and short not in commits_text:
            problems.append("commit {}: no 'Feature: <id>' trailer and no feature doc lists it "
                            "under Commits".format(short))

    # Remove: the steps name every upstream file the feature edits and every shared row, so
    # following them leaves nothing behind.
    for f in reg.FEATURES:
        if f.id in ALWAYS_ON or f.id not in docs:
            continue
        remove = section(docs[f.id], "Remove")
        parts = collect(f.id, reg)
        for path in parts["own"] + sorted(parts["upstream"]):
            if not names_file(remove, path):
                problems.append("{}: Remove must name {} (python3 scripts/fork/feature.py "
                                "checklist {} prints the steps)".format(reg.doc_path(f.id), path,
                                                                      f.id))
        for need in ("registry.py", "GLOSSARY.md", "UPSTREAM.md", REMOVED_DOC.split("/")[-1]):
            if need not in remove:
                problems.append("{}: Remove must name {}".format(reg.doc_path(f.id), need))

    for rel in ("UPSTREAM.md", "GLOSSARY.md"):
        text = read(rel) or ""
        for f in reg.FEATURES:
            if "`{}`".format(f.id) not in text:
                problems.append("{}: no row for `{}`".format(rel, f.id))
    return problems


def main():
    hook = "--hook" in sys.argv
    problems = check()
    if not problems:
        if not hook:
            print("Features OK")
        return 0
    out = sys.stderr if hook else sys.stdout
    print("Feature check failed (see AGENTS.md › Features):", file=out)
    for p in problems:
        print("- " + p, file=out)
    return 2 if hook else 1


if __name__ == "__main__":
    sys.exit(main())
