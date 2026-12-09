# 0002: Updates and Brew Features cannot be switched off

Date: 2026-12-09
Status: Accepted

## Context
Brew Features can switch features off. Switching off the update button would leave Magnus with
no way to receive the fix, and switching off Brew Features would hide the switches.

## Decision
`hr_update` and `hr_features` have `switch=False` in the registry: they are always on and show
"Always on". To rule them out, Magnus starts the official Blender or a plain build.

## Why
A broken feature must never block the path to its fix.
