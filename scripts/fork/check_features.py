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


def marker_files():
    out = subprocess.run(
        ["git", "grep", "-l", "-E", r"(# fork:|/\* fork)", "--", "."],
        cwd=ROOT, capture_output=True, text=True).stdout
    return [p for p in out.splitlines()
            if p not in OWN_FILES and not p.startswith(OWN_PREFIXES)]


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
                and name not in packages:
            problems.append("scripts/startup/{}: not in hr_features/registry.py".format(name))

    for name in sorted(os.listdir(os.path.join(ROOT, "docs", "features"))):
        stem = name[:-3] if name.endswith(".md") else name
        if not stem.startswith("_") and stem not in ids:
            problems.append("docs/features/{}: no feature with this id in registry.py".format(name))

    all_docs = "\n".join(docs.values())
    for path in marker_files():
        if path not in all_docs:
            problems.append("{}: has fork markers but no feature doc names it under Files".format(path))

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
