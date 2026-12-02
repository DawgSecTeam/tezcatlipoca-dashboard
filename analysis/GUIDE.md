# Run-summary guide (read this before writing any summary)

You are summarizing **past tezcatlipoca range runs** so the lead can decide what to fix in
**tlaloc** (the red agent), **the engine** (deploy/scrim harness at
`/home/hna/tezcatlipoca-dashboard/tezcatlipoca-engine`), **the competitions**
(`/home/hna/tezcatlipoca-dashboard/tezcatlipoca-competitions`) and **the dashboard**
(`/home/hna/tezcatlipoca-dashboard/dashboard` + `web/`).

You are NOT fixing anything. You are extracting evidence. Be concrete: name the file, the
line, the phase, the gate, the timestamp. A summary that could have been written without
opening the run is worthless.

## Where things live

Run dirs: `/home/hna/tez-dashboard-data/runs/<run-id>`. Inside a run dir you may find:

| Path | What it is |
|---|---|
| `run.log` | the operator's first surface: driver stdout/stderr + a final `[dashboard] <state> rc=…` line. **Always read this** (tail it if > 300 KB, and grep for `ERROR`, `Traceback`, `FAIL`, `refus`, `rc=`). |
| `comp/` | the per-run **workspace copy** of the competition. `comp/estate-state.json` = the range's whole state (identity, secrets, roster, resources, teardown, run.last_phase). `comp/Compfile`, `packet.md`, `boxes.json`, `injects/` = the competition definition. |
| `comp/.automated-tests/<scrim-key>/` | the scrim harness's own run dir: `run.json` (phases), `test.json` (verdict + gates + git rev + agents' IPs), `INTERACTION.md` (the harness's verdict + gate table), `RED-TEAM.md`, `BLUE-TEAM.md` (per-team narrative), `blue-teamN/` (agent working dir: `REPORT.md`, `LOG.md`, `NOTEBOOK.md`, `cycles/*.log`, `feed.log`), `evidence/red/` (tlaloc: `report.md`, `events-T+NNN.jsonl`, `tlaloc-journal.log`, `world.json`, `restore-table.json`), `evidence/engine/`, `evidence/harness/`, `verify.log`, `monitor.log`. |
| `evidence/` | what the dashboard collected out of the workspace after the run. Same shape as above, copied. |
| `engine/` | a worktree of the engine repo (only left behind on some crashed runs). |

`test.json`'s `verdict.status` is one of `GREEN` / `NOT READY` / `NO INTERACTION` /
`FAILED RUN`, with `gates_passed` / `gates_failed`. Gate meanings:
`/home/hna/tezcatlipoca-dashboard/tezcatlipoca-engine/docs/rehearsal-gates.md`. Known issues
the project already tracks: `.../docs/known-issues.md` — **do not re-report those as new
findings; cite them as `known-issues: <id>` when a run confirms one**, and say when a run
contradicts them.

## What to produce

One markdown file **per run dir**, at
`/home/hna/tezcatlipoca-dashboard/analysis/summaries/<run-id>.md`, in exactly this shape:

```markdown
# <run-id> — <comp> / <action> (<state>, rc=<rc>, <local timestamp>)

**One line:** what was attempted and how it ended.

## Facts
- engine ref / rev actually used, node + endpoint, teams, boxes, duration, phases with timings
- exit path: the last lines of run.log that decide the outcome (quote ≤ 5 lines)
- for scrims: verdict + gate table numbers (red takedowns, restore_reactions, blue cycles rc=0,
  restorations, injects, notebook entries, timeouts/window_cuts, max simultaneous down)

## What happened
5–15 lines of narrative: the sequence that mattered, not a transcript.

## Findings
Bulleted, each tagged with the component it is a finding about:
- [tlaloc] ... - [engine] ... - [comp:<name>] ... - [dashboard] ... - [harness] ...
Every finding names its evidence file (path or `INTERACTION.md §Red`). A finding you cannot
point at does not go in the file.

## Loose ends
Things that look wrong but you could not prove from this run alone. `none` if none.
```

Keep each file **under ~90 lines**. Dense, no filler, no praise. Log-only runs (a `verify`,
`start`, `destroy`, `redeploy` with a small `run.log` and no evidence tree) legitimately get a
short file — but still fill every section; write `nothing notable` rather than omitting a
heading.

## Rules

- Read-only work. **Never** modify, move, delete or reformat anything under
  `tez-dashboard-data` or the repos. Write only your own `analysis/summaries/*.md` files.
- Never copy a secret (password, token, API key, jar cookie) into a summary. Refer to
  `comp/estate-state.json §secrets` instead of quoting values.
- If two run dirs are different attempts of the same range, say so and cross-reference by id.
- Timestamps: the DB `created_at` is epoch seconds, local time; convert, don't guess.
- If a run dir is empty or has no `run.log`, that is itself a finding — record it and move on.
- Do not summarize a run you were not assigned; do not skip one you were.
