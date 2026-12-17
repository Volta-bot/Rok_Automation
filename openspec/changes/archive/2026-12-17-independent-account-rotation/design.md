# Design

## Context

The worker already gates Gmail login and starred character traversal with separate booleans. Start Automation currently derives the character flag from the quick farm buttons. A Gmail run without character traversal farms the character loaded by each login, which may differ from the first starred character.

## Goals

Translate the selected desktop scope into the existing CLI flags and let the worker verify the one eligible character in a Gmail-only farming run. Keep the current order, resume behavior, and defaults for full runs.

## Decisions

- Use the existing CLI flags and resolve the two effective switches before logging or launching a worker. The quick actions supply both effective switch values directly.
- Use the top boundary of the starred character list and the selected marker to locate the first character. Close the menus if the first row is active. If a different character is active, select the first row and wait for a verified load before farming. A Gmail login alone does not establish the current position.
- Store Gmail-first progress beside the existing Gmail state file. The existing path continues to hold full-rotation progress and local character history. This lets users resume either mode without importing the other mode's completion marks.
- Reuse account selection and navigation for optional routines. With both farming options off, skip world-map resource work entirely. Keep these runs in memory so they preserve saved farming progress and reports.

## Risks

The game can open the character list below its top. Require visible evidence of the starred section and a readable first row before starting farming, and use the existing login confirmation and timeout handling.

## Migration

The existing state file remains compatible. Create the separate Gmail-first file when the worker first saves progress for that scope.
