# run-f2ba1c52 — scrim-one-light / scrim (failed, rc=1, 2026-11-12 04:06)

**One line:** The scrim aborted three seconds in because the competition asks for `base-debian13-lite-fix` and the node only has `base-debian13-lite` — and the wrapper's 2 KB stderr tail cut the missing template's name out of run.log.

## Facts
- engine `main` @ `1351dec31cf1`; node `proxmox`, endpoint `https://10.0.0.150:8006`; intended 2 teams, 60 min, `--cycle-timeout 900 --keep-templates`; mgmt 10.0.0.252.
- DB: created 04:06:35 → ended 04:06:39 = **3 s**; rc=1; stage empty; estate 0 resources, `last_phase=0`.
- Cause (`comp/.automated-tests/untagged-20261112-090635/deploy.log:12`): `ERROR: box template(s) with no tagged template on the cluster: base-debian13-lite-fix. Clones would fail mid-apply; available: …` followed by ~45 available template names.
- `comp/boxes.json:17` (web01) and `:25` (db01) both request `template: "base-debian13-lite-fix"`; the availability list includes `base-debian13-lite` but no `-fix` variant.
- Exit path (`run.log:26-28`): `RuntimeError: deploy failed rc=1; stderr tail: oncloudinit, base-windows-server, challenge-broadneck-post-template, …` — the decisive `ERROR:` line was truncated off the front, so run.log never names the missing template; `[dashboard] failed rc=1`.
- This is the same drift the engine already tracks: known-issues "Box templates are per-node names; the competitions seed is drifted" (hdd-150 has no `-fix` names; reverting the seed breaks the node).
- Dir archived 2026-12-01 → `~/tez-run-archive/2026-11-12/run-f2ba1c52/`; paths below are run-relative.

## What happened
The scrim wrapper started a full deploy for a 60-minute event. The deploy printed its target and immediately refused because two of the three boxes point at a template name that does not exist on the cluster. The refusal itself is the right behaviour — it stopped before cloning — but the wrapper captured only the tail of stderr, so the run.log's last line begins mid-word in the availability list (`…oncloudinit, base-windows-server, …`) and the operator reading run.log alone cannot tell which template is missing. The full name survives only in the scrim's deploy.log.

## Findings
- [comp:scrim-one-light] `boxes.json:17,25` still request `base-debian13-lite-fix` while the node ships `base-debian13-lite`; this confirms `known-issues: Box templates are per-node names; the competitions seed is drifted` in the direction that breaks hdd-150 (`deploy.log:12`).
- [harness] The scrim wrapper truncates the deploy's stderr to its last ~2 KB, dropping the head of the decisive line: `run.log:26` starts at "oncloudinit, base-windows-server, …" and never contains the missing template name; only `deploy.log:12` does. The dashboard's most visible surface is therefore misleading on this class of failure.
- [engine] The preflight refusal is correct and cheap (3 s, no clone) and names the template; the only defect is the delivery of the message (`infra/gates.py` box-template check).
- [engine] The availability list is printed in full (~45 names, ~1.4 KB); a count plus the near-miss candidates would fit the log budget the wrapper assumes.
- [dashboard] The failure is recorded as a generic `scrim` rc=1 with empty stage/error, so the run list cannot distinguish a template-name drift from a cluster outage.

## Loose ends
- Whether the competition checkout or the node drifted last: the source tree at `tezcatlipoca-competitions/scrim-one-light/boxes.json` was not compared at the time of the run.
- Whether the same competition built successfully earlier with `base-debian13-lite` (run-7f9b1c50 at 10:19 the same day failed too, but its cause was not read for this batch).
