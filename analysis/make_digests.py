#!/usr/bin/env python3
"""Build one compact digest per run dir so summarizers read less and agree on facts.

`analysis/digests/<run-id>.md` carries: the DB row, the dir's shape (sizes, key files), the
decisive lines of `run.log` (first exception block + last 30 lines, redacted), and the
scrim verdict when the run produced one. Raw logs stay the authority for anything the digest
truncates — it says what it truncated.
"""
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

DATA = Path("/home/hna/tez-dashboard-data/runs")
OUT = Path("/home/hna/tezcatlipoca-dashboard/analysis/digests")
REPO = Path("/home/hna/tezcatlipoca-dashboard/tezcatlipoca-competitions")

# Match `name=value` / `name: value` only — a bare "PASSWORD not set" must survive verbatim
# (the old pattern swallowed the following word and turned "not set" into a fake redaction).
SECRET = re.compile(r"(password|passwd|token|secret|api[_-]?key|authorization)"
                    r"(\s*[=:]\s*)(\S+)", re.I)


def red(line):
    return SECRET.sub(lambda m: m.group(1) + m.group(2) + "<redacted>", line.rstrip())


def kb(p, n=4000):
    try:
        with open(p, errors="replace") as fh:
            fh.seek(max(0, os.path.getsize(p) - n))
            return fh.read()
    except OSError:
        return ""


def head(p, n=26):
    try:
        with open(p, errors="replace") as fh:
            return "".join(fh.readlines()[:n])
    except OSError:
        return ""


def err_blocks(p, want=2, span=14):
    """First `want` exception/error blocks, `span` lines each."""
    try:
        lines = open(p, errors="replace").read().splitlines()
    except OSError:
        return []
    out, i = [], 0
    pat = re.compile(r"(Traceback \(most recent call last\)|^ERROR|ERROR:|RuntimeError|"
                     r"Exception|refus|Collision|FAILED|rc=[1-9-])")
    while i < len(lines) and len(out) < want:
        if pat.search(lines[i]):
            out.append("\n".join(lines[i:i + span]))
            i += span
        else:
            i += 1
    return out


def scrim_block(run_dir):
    """Verdict + gates + agent detail for every evidence set this run produced."""
    out = []
    for pat in (str(run_dir / "evidence" / "*" / "test.json"),
                str(run_dir / "comp" / ".automated-tests" / "*" / "test.json")):
        for tj in sorted(__import__("glob").glob(pat)):
            try:
                m = json.load(open(tj))
            except Exception as exc:
                out.append(f"- `{tj}` unreadable: {exc}")
                continue
            v = m.get("verdict") or {}
            key = Path(tj).parent
            ip = key / "INTERACTION.md"
            gates = ""
            if ip.exists():
                txt = ip.read_text(errors="replace")
                keep = [l for l in txt.splitlines() if re.match(r"^\|\s*(red|blue)\s*\|", l)]
                gates = "\n".join(red(l) for l in keep)
            out.append(f"- **evidence set `{key.name}`** comp={m.get('comp_name')} "
                       f"teams={m.get('teams')} rev={(m.get('created_by') or {}).get('git_rev')} "
                       f"kind={m.get('kind')} verdict={v.get('status')} "
                       f"gates {v.get('gates_passed')}+/{v.get('gates_failed')}-/na{v.get('gates_na')}\n"
                       f"  verdict-source={v.get('source')}\n{gates}")
            inter = key / "INTERACTION.md"
            if inter.exists():
                body = [l for l in inter.read_text(errors="replace").splitlines()
                        if re.search(r"takedown|restore|cycles rc=0|notebook|injects|stall|Verdict|"
                                     r"foothold|distinct|down \*\*|score", l)]
                out.append("  INTERACTION.md lines:\n" +
                           "\n".join("    " + red(l) for l in body[:40]))
            for rep in sorted(key.glob("RED-TEAM.md")) + sorted(key.glob("*-TEAM.md")):
                out.append(f"  {rep.name}: {len(rep.read_text(errors='replace').splitlines())} lines")
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect("/home/hna/tez-dashboard-data/dashboard.sqlite3")
    db.row_factory = sqlite3.Row
    by_dir = {}
    for r in db.execute("select * from runs"):
        by_dir.setdefault(Path(r["run_dir"]).name, []).append(dict(r))
    written = 0
    for d in sorted(DATA.iterdir()):
        if not d.is_dir():
            continue
        name = d.name
        recs = by_dir.get(name, [])
        r = recs[0] if recs else {}
        lg = d / "run.log"
        size = subprocess.run(["du", "-sh", str(d)], capture_output=True, text=True).stdout.split()[0]
        stamp = time.strftime("%Y-%m-%d %H:%M",
                              time.localtime(r.get("created_at") or os.path.getmtime(d)))
        parts = [f"# digest {name} — {r.get('comp_id', '(no db row)')} / "
                 f"{r.get('action', '?')} ({r.get('state', '?')}, rc={r.get('returncode')}, {stamp})",
                 "",
                 f"- run_id={r.get('id', name)} engine_ref={r.get('engine_ref')} "
                 f"head={r.get('engine_head')} siblings={[x['id'] for x in recs[1:]] or 'none'}",
                 f"- db error field: {red(str(r.get('error') or ''))[:400]}",
                 f"- dir size {size}; " + ", ".join(
                     f"{p.name}({os.path.getsize(p) // 1024}KB)" if p.is_file() else f"{p.name}/"
                     for p in sorted(d.iterdir())[:12]),
                 f"- comp workspace present: {(d / 'comp').is_dir()}; "
                 f"estate doc: {(d / 'comp' / 'estate-state.json').is_dir() if False else (d / 'comp' / 'estate-state.json').exists()}"]
        if (d / "comp" / "estate-state.json").exists():
            try:
                st = json.load(open(d / "comp" / "estate-state.json"))
                idn = st.get("identity") or {}
                res = st.get("resources") or []
                run = st.get("run") or {}
                parts.append(f"- estate: comp={idn.get('comp_name')} run_id={idn.get('run_id')} "
                             f"mgmt_ip={idn.get('engine_mgmt_ip')} resources={len(res)} "
                             f"last_phase={run.get('last_phase')} phases_ok={run.get('phases_completed')} "
                             f"teardown_steps={len((st.get('teardown') or {}).get('steps', []))}")
                parts.append("  resource kinds: " + str(
                    {k: sum(1 for x in res if x.get('kind') == k) for k in sorted({x.get('kind') for x in res})}))
            except Exception as exc:
                parts.append(f"- estate doc unreadable: {exc}")
        if lg.exists():
            parts.append(f"- run.log {os.path.getsize(lg) // 1024} KB")
            eb = err_blocks(lg)
            if eb:
                parts.append("  ### first error/exception blocks\n" +
                             "\n---\n".join("```\n" + red(l) + "\n```" for l in eb))
            parts.append("  ### run.log tail\n```\n" +
                         "\n".join(red(l) for l in kb(lg, 4000).splitlines()[-28:]) + "\n```")
        else:
            parts.append("- **no run.log**")
        sb = scrim_block(d)
        if sb:
            parts.append("## scrim evidence in this run\n" + "\n".join(sb))
        # comp-side definition pointers
        comp = d / "comp"
        if comp.is_dir():
            cf = comp / "Compfile"
            if cf.exists():
                parts.append("### Compfile head\n```\n" + red(head(cf, 18)) + "```")
            at = comp / ".automated-tests"
            if at.is_dir():
                parts.append("### comp/.automated-tests sets: " +
                             ", ".join(sorted(p.name for p in at.iterdir())))
        (OUT / f"{name}.md").write_text("\n".join(parts) + "\n")
        written += 1
    print(f"wrote {written} digests to {OUT}")


if __name__ == "__main__":
    sys.exit(main())
