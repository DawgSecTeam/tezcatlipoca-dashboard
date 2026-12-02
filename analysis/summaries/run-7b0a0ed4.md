# run-7b0a0ed4 — scrim-one-light / scrim (failed, rc=1, 2026-11-18 01:00)

**One line:** A scrim that healed a pre-existing nginx outage by applying red's own restore recipe, passed the fire test — and then died because the requested blue model is not served by that endpoint.

## Facts
- engine `prep-snapshot @ cceeb9b`; run.log 7 KB.
- Fire test: `applied red's restore recipe for nginx (3 step(s))` → `pre-existing outage on nginx restored — proceeding` → after stop `scoreboard down=True, web01 http=000` → `restore attempt 1 — scoreboard up, web01 http=200` → `down_detected=True restored=True healed=True`.
- Red state pulled before teardown: `['world.json', 'events.jsonl']`.
- Exit: `blue model 'k2-horizon-2047' is not served by http://10.0.0.143:8082/v1 (served: k2-horizon-7b) — pass the endpoint's own model id` → rc=1.

## What happened
The harness did the hardest thing in this estate correctly — it healed an outage using red's own recorded restore recipe, then proved down/up/healed — and then aborted because the blue model name was not on the endpoint.

## Findings
- [harness] **The fire test can heal a pre-existing outage via red's restore recipe** — this is the fix run-2f39b62e/run-68b93318 needed and did not get (those runs refused; this rev healed). A genuine improvement between revs.
- [dashboard] Model-not-served is a **preflight failure discovered after the fire test**, i.e. after ~4 minutes and after mutating the range. It should be checked before any range work: the endpoint advertises its models, and the error even names the served set (`k2-horizon-7b`).
- [harness] `red state pulled before teardown: ['world.json','events.jsonl']` on a failed run is good hygiene — and contrasts with run-4c04214b where capture failed and the box was destroyed anyway.

## Loose ends
None on the harness; the requested model id (`k2-horizon-2047`) came from the run params, so a dashboard-side allow-list against the endpoint's `/v1/models` would have prevented it.
