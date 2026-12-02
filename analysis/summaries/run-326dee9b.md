# run-326dee9b — scrim-one-light / deploy (failed, rc=1, 2026-11-23 19:50)

**One line:** A `fix/scrim-core-2h` deploy of scrim-one-light on default slots refused in 2
seconds on a team-vmid collision (1210 team1/win02, 1212 team1/db01 already live on the node),
reusing this competition's kept templates — the third refusal in ten minutes on the same node.

## Facts
- DB row: queued 19:50:13, started 19:50:14 @ `78512ca24dd2` (ref `fix/scrim-core-2h`), ended
  19:50:16 state=`failed` rc=1, error field empty. Runtime **2 s**. `78512ca` is the engine
  checkout's current HEAD ("blue lanes: --blue-concurrency …").
- Command (`run.log:2`): `create-competition.py --comp-dir runs/run-326dee9b/comp --competition
  scrim-one-light --teams 2 --yes --hold-start` — **no `--scoring-vmid`, no
  `--team-identifiers`, no `--engine-mgmt-ip`** → all slots derived: banner
  `node=proxmox datastore=hdd tpl=955 engine-mgmt=10.0.0.252` (`run.log:14`).
- Preflight order (`run.log:15–20`): 2 cloud-init box templates; all 3 templates resolve, base
  955 present; engine template 1140 + goldens 1150 (win02) / 1151 (web01) / 1152 (db01)
  **"hold this competition's template — kept for reuse (rebuilt only on hash drift)"**;
  then the collision refusal — so no "vmids … are free" line and no datastore/bridge lines at all.
- Estate doc: run_id `run-c42fe95e`, resources = 0, `last_phase = 0`, no teardown; run dir 72 KB,
  no `.automated-tests`.
- Exit path (`run.log:19–21`):
      `  ERROR: this competition's infrastructure collides with VMs/bridges already on node 'proxmox' (another running competition?): team vmid 1210 (team1/win02), team vmid 1212 (team1/db01). Pick a free --scoring-vmid and/or non-overlapping TEZ_TEAM_IDENTIFIERS. Note the golden block sits at <scoring-vmid>+150 — a colliding golden vmid also means picking a different engine vmid.`
      `[dashboard] failed rc=1`

## What happened
An hour of scrim-one-light activity had just ended on this node: deploy run-c70db885
(16:42→18:03, slots scoring-vmid 3300 / identifiers 152,153 → team vmids 1720–1732),
redeploys, a start, a successful scrim run-3f98122a, and a **full destroy run-6772d700 that
succeeded at 19:07:41** (`dashboard.log:719–721`). Forty-nine minutes later this deploy asked
for the *default* block and the gate found live team boxes at 1210 and 1212. Two retries in the
same default shape failed the same way (run-000e0ff2 at 19:55, 9 s), and the third attempt
run-84f36292 at 20:00 succeeded and ran 1h17m (`dashboard.log:726–732`). Nothing was created
here; auto-reclaim correctly no-oped (`dashboard.log:726`: "auto-reclaim for run-326dee9b:
workspace records no VMs, nothing to reclaim").

## Findings
- [engine] The collision gate fired *before* the "all team vmids and team bridges are free"
  line, i.e. it short-circuits the rest of preflight in 2 s — the cheap, correct order
  (`run.log:19`). It refused on exactly 2 of 6 team slots, so the check is per-vmid and precise.
- [engine] The refusal names vmid + box name but **not the owning comp/run tag** — "(another
  running competition?)" is a guess. AGENTS.md's rule for occupied slots is "a refusal naming
  the owner, never a silent default"; contrast run-2f49d413's IP refusal, which did name the
  VM (`1420 (quotient-engine on proxmox)`). Evidence: `run.log:19` vs `run-2f49d413/run.log:54`.
- [engine] The default placement is the trap: with no `--scoring-vmid`/`--team-identifiers` the
  deploy derives engine 1000 / template 1140 / goldens 1150+ / team block 121x — the same block
  recorded for the Nov 12 range `run-f6176a71` (`run_id run-a3bb47bc`, roster `team1-win02:
  1210`, `team1-db01: 1212`, `/home/hna/tez-run-archive/2026-11-12/run-f6176a71/comp/
  estate-state.json`). AGENTS.md already says "no `knobs.team_identifiers` on a shared node,
  where the default 101+ block is commonly already occupied — set it explicitly".
- [dashboard] A failed preflight deploy still mints a fresh engine run id (`run-c42fe95e`) and a
  stub `estate-state.json`; two such stubs in ten minutes (run-326dee9b, run-000e0ff2) are
  indistinguishable from real ranges in the ledger except by `resources = 0`.
- [dashboard] The queue re-offered the same doomed default twice before a shape that worked;
  nothing in the failed rows records the derived slot plan, so the retry advice ("pick a free
  `--scoring-vmid`") is not visible in the UI, only in the log line.
- [engine] Template lifecycle confirmed healthy here: 1140/1150/1151/1152 were re-adopted by
  hash stamp on a **fresh** workspace (`run.log:16–18`), which **contradicts**
  `known-issues: A failed deploy's reclaim throws away the templates it built` for current
  behaviour — the reclaim now submits `teams_only` destroy (`dashboard/runner.py:973–976`).
- [tlaloc] nothing notable — the run never reached a red phase.

## Loose ends
- Who owned 1210/1212 on 11-23. `run-f6176a71` is the only archived workspace that ever records
  them and its teardown claims "destroyed 10" at 2026-11-12 07:20 — so either that destroy
  missed exactly two team boxes (11-day orphan) or a range deployed outside the dashboard
  re-used the default block. Unprovable from this run dir; needs a node-side `qm list` history.
- Whether run-84f36292 succeeded by moving to other slots or because the orphans vanished.
