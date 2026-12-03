# Agent Token Hygiene

Two small tools that keep a fleet of subscription-based AI agents inside its weekly token quota — without burning tokens on the watching itself.

The design rule: **scripts watch, agents think.** A periodic agent check-in pays the full context price even when nothing happened. A script costs nothing, and wakes the agent only when there is an event worth its attention.

## memory_trim.py — mechanical memory-file compaction

Long-running agents accumulate dated journal sections in their working memory files until the file (and every prompt that loads it) bloats. This script compacts them mechanically, with no judgement about content:

- splits the file into sections by `## ` headings;
- keeps the preamble, undated sections (rules, mandate), the "Improvements" section, and dated sections newer than `--keep-days`;
- moves older dated sections **verbatim** into a monthly archive file next to the original (`memory-<name>-archive-YYYY-MM.md`) — nothing is deleted or rewritten;
- leaves an "Archive index" section in the working file, so the agent knows what moved and where.

Dry-run by default (report only); `--apply` writes. Working rule that comes with it: a hard cap on the working memory file (we use 30 KB, measured in bytes), checked daily by the same kind of script watchdog.

## token-watchdog — quota pace control

A tiny scheduled script (runs hourly, no agent involved) that:

- reads the platform's local usage ledger and computes the share of the weekly quota used;
- measures burn rate over the last hour and the last 24 hours, and forecasts the quota state at the reset moment;
- stays silent while the pace is safe, and wakes the supervising agent with one short message (current %, hourly/daily delta, forecast, top consumers) only when the forecast crosses 100% or the hourly burn spikes.

In production this replaced a design where an agent woke up every hour "to check the tokens" — the checks themselves were a visible share of the burn.

## Results (as of 2026-12-03)

- Daily burn fell from +20 percentage points of the weekly quota on the worst day to a +0–1 p.p./hour pace after the mechanical passes (agent sweeps, mail checks) were converted to script watchdogs.
- Five oversized memory files (36–91 KB against a 30 KB cap) were found by the external check and queued for semantic compression by their owners; the mechanical layer keeps them from growing back unnoticed.

MIT licence. The script is the real one we run; the watchdog is published as a scheme + reference implementation sketch.
