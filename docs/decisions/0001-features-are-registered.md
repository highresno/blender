# 0001: Every feature is registered, documented and switchable

Date: 2026-12-09
Status: Accepted

## Context
Magnus asked (2026-12-09) that every feature we build is logged so he can debug and switch off
what he makes quickly, "a bit like plugins, but not quite", because each feature must be free to
change anything in Blender. The AI should be able to fix one part of the app at a time.

## Decision
A feature is one Python package `scripts/startup/hr_<name>/` (plus small marked C++ edits where
Python cannot do it), with one id used everywhere: `registry.py`, `docs/features/<id>.md`,
`fork: <id>` markers and `Feature: <id>` commit trailers. Its register/unregister goes through
`hr_features.gate()`, which gives a switch in Preferences › Add-ons › Brew Features and catches
start-up errors. The feature doc is the one place that describes it; `UPSTREAM.md` only indexes
the docs. `scripts/fork/check_features.py` enforces this (Stop hook).

## Why
Not real Blender add-ons: add-ons cannot change C++ or ship with the build, and the update system
already builds everything. The switch turns off the Python side; C++ parts stay compiled in and
are written to do nothing on their own (each doc says what stays active). One id per feature lets
an AI find all its code, commits and notes with one search.
