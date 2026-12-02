# run-28e04d7c — snap-trial-c2 / destroy (succeeded, rc=0, 2026-11-16 16:17)

**One line:** Full teardown of a 1-box snap-trial-c2 range: 6 objects + red01 destroyed, evidence
collected and archived first, and the ownership-tag guard correctly refused to touch a foreign VM
sharing the vmid space.

## Facts
- engine `origin/prep-snapshot` @ `efefb47afe88` (`analysis/digests/run-28e04d7c.md:3`); log
  `/home/hna/tez-dashboard-data/runs/run-28e04d7c/run.log` (3 KB; no comp copy, no evidence tree).
- cmd: `destroy-competition.py --comp-dir .../run-534ed5ca/comp --yes` (run.log:2); target
  `endpoint=https://10.0.0.150:8006 node=proxmox datastore=hdd tpl=955 engine-mgmt=10.0.0.252`;
  comp `snap-trial-c2`, Teams 1, Boxes 1 type `web01 — base-debian13-lite` (run.log:9-14).
- Window 16:17:51 → 16:18:49 ≈ 58 s (`dashboard.log`).
- Artifact collection: `absent=1, failed=0, ok=5, skipped=3, unreachable=0, unrecoverable=0
  (files=6)`, archived to `~/.tezcatlipoca/automated-tests/comp/run-eb47dcd8` (run.log:10-13).
- Destroyed: `team_box team1-web01`, `golden golden-web01`, `quotient-engine`, `engine_template`,
  bridges `vmbr151` + `vmbrReb47dcd8` → `[estate] ok — destroyed 6`; plus `red01 vmid 3460` on
  10.0.0.249 (`[red01] ok`), `[remote_access] ok`, `estate clean for this ownership set`.
- No verdict/gate table — a teardown, not a scrim.

## What happened
Collection ran before destruction, as required, and found every declared document. red01's verdict
was captured from 10.0.0.249, `tlaloc.service` stopped, the VM destroyed. Then the pre-stop sweep
hit a name collision: `team1-web01` at **vmid 1852** carried tags
`comp-sliver-practice-4box;run-4c4a9507;tezcatlipoca`, which miss this deploy's ownership set
`['comp-snap-trial-c2','run-eb47dcd8','tezcatlipoca']`, so the teardown skipped it and went on to
pre-stop the real one at vmid 1710. Six owned objects then went, bridges last, and verification
came back clean.

## Findings
- [engine] The tag-matching safety rail worked in a live vmid-reuse situation: a box named
  identically to this comp's box, at a vmid this comp had once used, was refused because its tags
  named another competition's run — and the refusal text correctly guesses why
  ("likely ANOTHER run of this competition ID"). Evidence: run.log:17; compare run-1c12fe61
  run.log:53-56, where vmid 1852 was that same sliver-practice-4box `team1-web01` being destroyed
  four days earlier, and run-1e6a775e run.log:7, where `run-4c4a9507` is a live 6-guest range on
  the node.
- [engine] red01 **vmid 3460** destroyed here at `10.0.0.249` was re-adopted 2 h 30 min later as
  scrim-one-light's red01 at `10.0.0.245` (`/home/hna/tez-dashboard-data/runs/run-1e6a775e/run.log:58`).
  vmids recycle across competitions as slots free up, so any red01 identity check keyed on vmid
  alone is unsound; IP + tag set is the only safe key.
- [engine] `Mode: FULL` semantics held — `golden golden-web01` and `engine_template` both destroyed
  (run.log:24-25), i.e. this practice range's tested artifacts are gone, per
  `known-issues: A failed deploy's reclaim throws away the templates it built`. For a *successful*
  teardown of a finished practice run that is the documented intent, but there is no
  "goal met → reclaim templates, keep for reuse" middle path.
- [dashboard] Nothing left behind; this is the reclaim itself, and it is the only one of my 14 runs
  whose workspace (`run-534ed5ca/comp`) had already produced an archived artifact set outside the
  run dir (`~/.tezcatlipoca/automated-tests/comp/run-eb47dcd8`). The dashboard's own run dir kept
  only `run.log`.

## Loose ends
- Whether the skipped `vmid 1852` box should have been a hard error: two competitions using the same
  vmid for the same box name means `--teams-only`/resume tooling that selects by name could pick
  the wrong one. Not exercised by this run, which selected correctly.
- `absent=1` in the collection line — which document was missing; `collection.json` lives in the
  other run's workspace, not here.
