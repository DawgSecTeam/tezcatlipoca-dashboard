# run-57d8ae2d — cde-2026 / resume_deploy (failed, rc=1, 2026-11-13 03:41)

**One line:** c3rberus bootstrap failed on `apt: Unable to locate package rust-openssl` — a package the Ubuntu noble repos do not have under that name.

## Facts
- engine `main @ 9e32f6c`; run.log 6 KB.
- Exit: `phases/final.py:103` → `c3rberus_ops.py:222 install` → `RuntimeError: c3rberus bootstrap failed on red01:` + apt output tail ending `E: Unable to locate package rust-openssl`.
- Preceding lines show a normal `apt` run against noble/noble-security/noble-updates/noble-backports.

## What happened
c3rberus's bootstrap installs an apt package list that includes `rust-openssl`, which is not a noble package (the crate is `librust-openssl-dev`/`libssl-dev`). apt rejected it and the whole phase aborted.

## Findings
- [engine] A **typo-class dependency** in c3rberus's package list kills every deploy of the competition: `rust-openssl` vs `librust-openssl-dev`. It is deterministic and would fail on a fresh host every time.
- [engine] The 1200-byte output tail happens to contain the decisive `E:` line here, but only because apt failed early; a noisy install would bury it.
- [engine] Together with run-40433265 (`certipy-ad unavailable`) this shows c3rberus's bootstrap is the least reliable stage in the deploy: two different dependency-resolution failures days apart.

## Loose ends
none
