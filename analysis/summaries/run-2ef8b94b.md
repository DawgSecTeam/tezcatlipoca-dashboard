# run-2ef8b94b — tiny-linux / deploy (failed, rc=1, 2026-11-13 13:10)

**One line:** A one-box tiny-linux deploy refused itself in 2 seconds at the remote-access
config gate — the run host's profile had no headscale block while the competition leaves remote
access on — so no preflight ran and nothing was created.

## Facts
- DB row: queued 13:10:28, started 13:10:29 @ `c225f0c82897` (ref `prep-snapshot`), ended
  13:10:31 state=`failed` rc=1, error field empty. Total runtime **2 s**.
- Command (`run.log:2`): `create-competition.py --comp-dir runs/run-2ef8b94b/comp --competition
  tiny-linux --teams 1 --yes --scoring-vmid 3300 --team-identifiers 151 --engine-mgmt-ip
  10.0.0.254 --hold-start`; banner: endpoint `https://10.0.0.150:8006` node=proxmox
  datastore=hdd tpl=955 engine-mgmt=10.0.0.254 (`run.log:15`).
- Estate doc: `comp/estate-state.json` — comp `tiny-linux`, run_id `run-7773a43d`, **resources
  = 0**, `run.last_phase = 0`, no teardown steps. Roster untouched; no `.deploy.lock` content,
  no `.automated-tests` dir at all (dir size 36 KB, digest `run-2ef8b94b.md:5–8`).
- Exit path (`run.log:16–18`):
      `  Effective target: endpoint=https://10.0.0.150:8006 node=proxmox datastore=hdd tpl=955 engine-mgmt=10.0.0.254`
      `  ERROR: remote access is enabled but TEZ_HEADSCALE_URL, TEZ_HEADSCALE_SSH_HOST, TEZ_HEADSCALE_SSH_USER, TEZ_HEADSCALE_SSH_PASSWORD not set. Add the headscale block to the config profile (tezcatlipoca.example.toml and docs/remote-access.md).`
      `[dashboard] failed rc=1`

## What happened
The driver printed the banner, then refused before the first preflight line: remote access was
on (the competition does not opt out — `comp/Compfile` carries `portal 1` and **no**
`remote_access` line) while none of the four `TEZ_HEADSCALE_*` values existed in the run's
environment. Zero API calls, zero VMs, zero evidence. The dashboard logged the reclaim check
and correctly found nothing to reclaim (`dashboard.log:314`: "auto-reclaim for run-2ef8b94b:
workspace records no VMs, nothing to reclaim").

## Findings
- [engine] The gate is a hard refusal with an actionable message, and it fires **before**
  preflight (`run.log:15–16`): correct order, but it means a whole queued run costs 2 s and
  records nothing about *which* of the four variables is missing (the message lists all four).
- [comp:tiny-linux] `comp/Compfile:1–7` sets `portal 1`, `red.c2 off`, difficulty 1 and no
  `remote_access 0`. Every other practice competition in this batch opts out explicitly with a
  comment citing `docs/remote-access.md` (`run-2f49d413/comp/Compfile:9–12`,
  `run-326dee9b/comp/Compfile:9–12`). A minimal availability range that never hosts remote
  players should not inherit the default-ON posture.
- [dashboard] The per-run worktree inherits the *service's* environment, not a node profile
  with the headscale block — the same class of failure the runner already guards for other deps
  (`dashboard/runner.py:61–66`, `DRIVER_DEPS`, "a stale venv costs a refusal, not a run"). A
  missing `TEZ_HEADSCALE_*` block is a submit-time-checkable config fact that cost a run.
- [engine] Ref `prep-snapshot` @ `c225f0c82897`: nothing in the run records whether that branch
  even supports the current headscale config schema; the DB `engine_ref` shows only the name.
- [dashboard] No `.automated-tests` staging dir was created for a deploy that died at the config
  gate, so the run has no evidence tree and the UI's evidence tab is empty by construction
  (digest `run-2ef8b94b.md:5`: "dir size 36K; comp/, run.log(0KB)" — run.log is 980 B, the
  digest's size column rounds it to 0).

## Loose ends
- Whether `remote_access` defaults to on in `engine/estate/config.py` for a Compfile that omits
  it (the run's behaviour proves the effective value, not the code default).
- Whether other `prep-snapshot` deploys from the same service environment carried the headscale
  values (i.e. whether the block drifted out of the profile between 11-12 and 11-13).
