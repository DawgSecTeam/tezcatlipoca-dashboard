# run-7ca90c31 — splunk-scenario / deploy (succeeded, rc=0, 2026-11-24 10:05)

**One line:** the three-box-per-team splunk-scenario SOC range deployed clean and was held at start; three 8-minute scrims and a destroy on the same workspace followed within 100 minutes.

## Facts
- engine `origin/prep-snapshot` @ 5142f200b2e1; https://10.0.0.150:8006, proxmox/hdd, tpl 955, engine-mgmt 10.0.0.253; teams 1 (160), scoring-vmid 3360.
- duration 41.3 min (10:05:12 → 10:46:32); slowest ops `[3] engine_from_template` 23.6 s, `[2] wait_engine_ssh` 21.0 s, `[3] push_event_conf` 11.8 s; 3 boxes per island (splunk01, win01, web01) + engine; 5 injects created at start.
- Compfile: `remote_access 0`, `red.pacing.start 1` / `end 3` / `endgame 4`, `red.clef_url https://litellm.dawgsec.com`, `red.c2_callback_port 80`, `firewall_dnat 80->10.0.0.246`, `red.c2_prep_transports https,dns`, `red.c2_prep_timeout 21600`.
- exit path (run.log tail):
```
  splunk-scenario is live
  START HELD:    the competition is NOT started — begin it with
[dashboard] succeeded rc=0
```

## What happened
Preflight, engine template, engine, 3-box cloning and event.conf push completed in 41 minutes; the range was held at start with 5 injects. The workspace was then used for three short scrims (run-14f621e3 10:46, run-77f4d045 11:05, run-f9b164a8 11:30), three redeploys (11:01, 11:26) and destroy run-80eef5b6 at 11:45, which wrote the teardown now in this run's estate document ("destroyed 10" at 11:47).

## Findings
- [comp:splunk-scenario] The Compfile carries a workaround for a gate that mis-judges this range's size: "A5: a 3-box range cannot hold the estate-wide 2/4/6 down — judged against them it invents FAILs (run-bd70a985: 3<4 on a range that tops out at 3)", hence `pacing.endgame 4`. The later scrim in this workspace did scrape past at exactly `max_simultaneous_down 4 >= 4 PASS`. Evidence: `comp/Compfile §red.pacing`; `comp/.automated-tests/run-4d9f2066/INTERACTION.md §Gates`.
- [comp:splunk-scenario] `red.c2_prep_timeout 21600` (6 h) with `https,dns` transports — a C2 prep budget 45× the 8-minute scrim window these runs use; if C2 prep ever stalls it outlives the event and the teardown. Evidence: `comp/Compfile §red.c2_prep_timeout`; DB rows of the three scrims (duration-min 8).
- [harness/gate] All three scrims on this workspace are `FAILED RUN` with `blue cycles_rc0 0`, `restorations 0`, `injects 0`, `notebook_entries 0` — the short-window pattern already tracked (ledger findings 14/15), not a defect of this deploy. Evidence: `comp/.automated-tests/run-4d9f2066{,-run2,-run3}/INTERACTION.md §Blue`.
- [dashboard] The deploy's estate is a later destroy's: `teardown.run_id=run-4d9f2066`, `destroyed 10`, `updated_at=2026-11-24T11:47:01` vs DB `ended_at=10:46:32`; `resources=0` at review time, so the deploy looks empty. Evidence: `comp/estate-state.json §teardown`; dashboard.sqlite3 row.
- [dashboard] `run.log` prints plaintext logins for admin/scoring/inject/team and the box credlist (values not copied). Evidence: `runs/run-7ca90c31/run.log:60-69`.
- [dashboard] The engine id (run-4d9f2066) that names the evidence sets and the teardown is absent from the DB; only comp name + dir path tie them together. Evidence: `comp/estate-state.json §identity`, `comp/.automated-tests/index.json`.

## Loose ends
- Whether `red.clef_url` (litellm.dawgsec.com) was reachable from red01 is red-side evidence not collected for a held deploy; the scrim RED-TEAM.md would show it.
- The three scrims are separate batch items; their verdicts are cited only as workspace context here.
- The estate `templates` block and the 5 injects are the only run-specific artifacts left; the range itself was torn down at 11:45 by a separate destroy run.
