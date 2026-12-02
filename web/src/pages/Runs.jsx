// Every run the service has executed: filterable table plus a detail drawer with the
// stage timeline, event list, live log and collected artifacts.
import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, onTokenChanged } from '../api'
import TopNav from '../components/Nav'
import { Button, Card, ErrorBanner, SearchInput, Spinner } from '../components/ui'
import { EmptyState, Icon, PageHeader, agoMs, fmtSpan, useSlashFocus, useTick } from '../components/kit'
import {
  ACTION_LABEL, ArtifactsList, EventList, LogView, StageStrip, StatePill, stageLabel,
  useRunActions, useRunEvents, useRunLog,
} from '../components/runui'

const FILTERS = ['all', 'running', 'queued', 'paused', 'pausing', 'failed', 'succeeded', 'cancelled']
const terminal = (s) => s === 'succeeded' || s === 'failed' || s === 'cancelled'
const PAGE_SIZE = 60

const VERDICT_CLASS = {
  GREEN: 'bg-accent-soft text-accent',
  'NOT READY': 'bg-sunken text-muted',
}

export function VerdictCell({ r }) {
  if (!r.verdict) return <td className="px-4 py-2.5 text-xs text-faint">—</td>
  const cls = VERDICT_CLASS[r.verdict] || 'bg-danger-soft text-danger'
  return (
    <td className="px-4 py-2.5">
      <span className={`chip px-2 py-0.5 text-[10px] font-semibold ${cls}`}
        title={`Scrim verdict ${r.verdict}${r.score != null ? ` — score ${r.score}` : ''}${r.evidence_key ? ` (set ${r.evidence_key})` : ''}`}>
        {r.verdict}{r.score != null ? ` · ${r.score}` : ''}
      </span>
    </td>
  )
}

function Row({ r, selected, onPick }) {
  const err = terminal(r.state) && r.error ? String(r.error) : ''
  return (
    <>
      <tr onClick={() => onPick(r.id)} className={`cursor-pointer transition hover:bg-sunken/50 ${selected ? 'bg-accent-soft/50' : ''}`}>
        <td className="px-4 py-2.5"><StatePill state={r.state} /></td>
        <td className="px-4 py-2.5 font-mono text-sm font-medium">{r.comp_id}</td>
        <td className="px-4 py-2.5 font-mono text-xs text-muted" title={r.id}>
          <a href={`/c/${encodeURIComponent(r.comp_id)}/runs/${encodeURIComponent(r.id)}`}
            onClick={(e) => { e.preventDefault(); e.stopPropagation(); onPick(r.id) }}
            className="transition hover:text-accent hover:underline">{r.id.replace(/^run-/, '')}</a>
        </td>
        <td className="px-4 py-2.5 text-sm text-muted">{ACTION_LABEL[r.action] || r.action}</td>
        <td className="max-w-44 truncate px-4 py-2.5 text-xs text-muted" title={r.stage || ''}>{stageLabel(r) || '—'}</td>
        <td className="px-4 py-2.5 text-xs text-muted">{agoMs(r.started_at || r.created_at) || '—'}</td>
        <td className="px-4 py-2.5 text-xs tabular-nums text-muted">{fmtSpan(r.started_at || r.created_at, r.ended_at)}</td>
        <td className="px-4 py-2.5 font-mono text-xs tabular-nums text-muted">{r.returncode ?? '—'}</td>
        <VerdictCell r={r} />
      </tr>
      {err && (
        <tr className={`cursor-pointer transition hover:bg-sunken/50 ${selected ? 'bg-accent-soft/50' : ''}`} onClick={() => onPick(r.id)}>
          <td colSpan={9} className="pb-2.5 pl-14 pr-4 pt-0">
            <span className="flex items-start gap-2 text-xs text-danger" title={err}>
              <Icon name="warn" className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span className="line-clamp-2">{err}</span>
            </span>
          </td>
        </tr>
      )}
    </>
  )
}

const durMs = (r) => ((r.ended_at || Date.now() / 1000) - (r.started_at || r.created_at)) * 1000

function parseSearchQuery(q) {
  const parts = []
  let i = 0
  while (i < q.length) {
    while (i < q.length && /\s/.test(q[i])) i++
    if (i >= q.length) break
    if (q[i] === '"') {
      const end = q.indexOf('"', i + 1)
      if (end !== -1) {
        const value = q.slice(i + 1, end).trim().toLowerCase()
        if (value) parts.push({ type: 'phrase', value })
        i = end + 1
        continue
      }
      i += 1
      continue
    }
    const start = i
    while (i < q.length && !/\s/.test(q[i])) i++
    const token = q.slice(start, i)
    const colon = token.indexOf(':')
    if (colon > 0 && colon < token.length - 1 && /^[a-zA-Z_]+$/.test(token.slice(0, colon))) {
      parts.push({ type: 'field', field: token.slice(0, colon).toLowerCase(), value: token.slice(colon + 1).toLowerCase() })
    } else if (token) {
      parts.push({ type: 'word', value: token.toLowerCase() })
    }
  }
  return parts
}

function matchesSearchRun(r, parts) {
  if (!parts.length) return true
  const searchText = `${r.comp_id} ${r.id} ${r.action} ${ACTION_LABEL[r.action] || ''} ${r.engine_ref || ''} ${r.stage || ''} ${r.error || ''}`.toLowerCase()
  for (const part of parts) {
    if (part.type === 'phrase' || part.type === 'word') {
      if (!searchText.includes(part.value)) return false
    } else if (part.type === 'field') {
      let ok = false
      if (part.field === 'comp') ok = (r.comp_id || '').toLowerCase().includes(part.value)
      else if (part.field === 'action') ok = `${r.action} ${ACTION_LABEL[r.action] || ''}`.toLowerCase().includes(part.value)
      else if (part.field === 'state') ok = (r.state || '').toLowerCase().includes(part.value)
      else if (part.field === 'stage') ok = (r.stage || '').toLowerCase().includes(part.value)
      else ok = searchText.includes(part.value)
      if (!ok) return false
    }
  }
  return true
}

// Retries repeat: N quick identical terminal runs collapse into one expandable group row.
function collapseRuns(rows) {
  const groups = []
  for (const r of rows) {
    const g = groups[groups.length - 1]
    const first = g?.runs[0]
    if (
      first && terminal(r.state) && durMs(r) < 15000 && durMs(first) < 15000
      && first.comp_id === r.comp_id && first.action === r.action && first.state === r.state
      && (first.error || '') === (r.error || '') && (first.returncode ?? '') === (r.returncode ?? '')
    ) g.runs.push(r)
    else groups.push({ runs: [r] })
  }
  return groups
}

function GroupRow({ g, selected, onPick }) {
  const [open, setOpen] = useState(false)
  const r = g.runs[0]
  const n = g.runs.length
  const err = terminal(r.state) && r.error ? String(r.error) : ''
  return (
    <>
      <tr onClick={() => onPick(r.id)} className={`cursor-pointer transition hover:bg-sunken/50 ${selected ? 'bg-accent-soft/50' : ''}`}>
        <td className="px-4 py-2.5"><StatePill state={r.state} /></td>
        <td className="px-4 py-2.5 font-mono text-sm font-medium">{r.comp_id}</td>
        <td className="px-4 py-2.5">
          <div className="flex items-center gap-2">
            <a href={`/c/${encodeURIComponent(r.comp_id)}/runs/${encodeURIComponent(r.id)}`}
              onClick={(e) => { e.preventDefault(); e.stopPropagation(); onPick(r.id) }}
              className="font-mono text-xs text-muted transition hover:text-accent hover:underline" title={r.id}>
              {r.id.replace(/^run-/, '')}
            </a>
            <button type="button" onClick={(e) => { e.stopPropagation(); setOpen((o) => !o) }}
              title={open ? 'Collapse grouped attempts' : `${n} identical quick attempts — click to expand`}
              className="chip bg-danger-soft px-2 py-0.5 text-[10px] font-semibold text-danger hover:opacity-85">
              ×{n}
            </button>
          </div>
        </td>
        <td className="px-4 py-2.5 text-sm text-muted">{ACTION_LABEL[r.action] || r.action}</td>
        <td className="max-w-44 truncate px-4 py-2.5 text-xs text-muted" title={r.stage || ''}>{stageLabel(r) || '—'}</td>
        <td className="px-4 py-2.5 text-xs text-muted">{agoMs(r.started_at || r.created_at) || '—'}</td>
        <td className="px-4 py-2.5 text-xs tabular-nums text-muted">{fmtSpan(r.started_at || r.created_at, r.ended_at)}</td>
        <td className="px-4 py-2.5 font-mono text-xs tabular-nums text-muted">{r.returncode ?? '—'}</td>
        <VerdictCell r={r} />
      </tr>
      {err && (
        <tr className={`cursor-pointer transition hover:bg-sunken/50 ${selected ? 'bg-accent-soft/50' : ''}`} onClick={() => onPick(r.id)}>
          <td colSpan={9} className="pb-2.5 pl-14 pr-4 pt-0">
            <span className="flex items-start gap-2 text-xs text-danger" title={err}>
              <Icon name="warn" className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span className="line-clamp-2">{err}</span>
            </span>
          </td>
        </tr>
      )}
      {open && g.runs.map((x) => <Row key={x.id} r={x} selected={selected === x.id} onPick={onPick} />)}
    </>
  )
}

function Drawer({ runId, onClose }) {
  useTick(1000)
  const [run, setRun] = useState(null)
  const [events, setEvents] = useState([])
  const [err, setErr] = useState(null)
  const log = useRunLog(runId)
  const { updated, live } = useRunEvents(runId, (ev) => {
    if (ev.seq != null) setEvents((e) => (e.some((x) => x.seq === ev.seq) ? e : [...e, ev].sort((a, b) => (a.seq || 0) - (b.seq || 0))))
    api.run(runId).then(setRun).catch(() => {})
  })

  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape' && !e.defaultPrevented) onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  useEffect(() => {
    setRun(null); setEvents([]); setErr(null)
    api.run(runId).then(setRun).catch(setErr)
    api.runEvents(runId, 0).then((r) => setEvents(r.events || [])).catch(() => {})
  }, [runId])

  const { cancel, pause, resume, live: runLive, held, canPause } = useRunActions(run, () => {
    api.run(runId).then(setRun).catch(() => {})
  })

  return (
    <div className="fixed inset-0 z-40 flex justify-end overscroll-contain bg-fg/25 backdrop-blur-[2px] dark:bg-black/55" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <aside className="flex h-full w-[min(48rem,100vw)] flex-col border-l border-edge bg-surface shadow-lg" aria-label="Run details">
        <div className="flex items-start justify-between gap-4 border-b border-line px-6 py-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2.5">
              <h2 className="display text-2xl">{run ? `${ACTION_LABEL[run.action] || run.action} · ${run.comp_id}` : 'Run'}</h2>
              {run && <StatePill state={run.state} />}
              {run?.verdict && (
                <span className={`chip px-2 py-0.5 text-[10px] font-semibold ${VERDICT_CLASS[run.verdict] || 'bg-danger-soft text-danger'}`}>
                  {run.verdict}{run.score != null ? ` · ${run.score}` : ''}
                </span>
              )}
            </div>
            <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 font-mono text-xs text-faint">
              <span>{runId}</span>
              {run && <span title="Engine ref">{run.engine_ref || 'main'}</span>}
              {run && <span>rc {run.returncode ?? '—'}</span>}
              {run && (
                <Link to={`/c/${encodeURIComponent(run.comp_id)}/runs/${encodeURIComponent(runId)}`}
                  className="font-sans font-semibold text-accent hover:underline">
                  Open full page ↗
                </Link>
              )}
            </div>
          </div>
          <div className="flex shrink-0 items-center gap-2">
            {canPause && <Button onClick={pause} className="!py-1.5 text-xs"><Icon name="pause" />Pause</Button>}
            {held && <Button variant="primary" onClick={resume} className="!py-1.5 text-xs"><Icon name="play" />Resume</Button>}
            {runLive && <Button variant="danger" onClick={cancel} className="!py-1.5 text-xs"><Icon name="warn" />Cancel</Button>}
            <button type="button" onClick={onClose} className="btn btn-ghost h-8 w-8 !p-0 text-faint" aria-label="Close">✕</button>
          </div>
        </div>

        <div className="min-h-0 flex-1 overflow-auto overscroll-contain p-6">
          <ErrorBanner error={err} />
          {!run && !err && <div className="flex justify-center p-10"><Spinner /></div>}

          {run && (
            <div className="space-y-6">
              <section>
                <h3 className="label">Stages</h3>
                <StageStrip action={run.action} stage={run.stage} state={run.state} endedAt={run.ended_at}
                  stageEvents={events.filter((e) => e.kind === 'stage')} />
              </section>

              <section className="grid grid-cols-2 gap-3 rounded-xl border border-line bg-sunken/40 p-3.5 text-xs sm:grid-cols-3">
                {[
                  ['Created', agoMs(run.created_at) || '—'],
                  ['Started', agoMs(run.started_at) || '—'],
                  ['Ended', run.ended_at ? agoMs(run.ended_at) : '—'],
                  ['Duration', fmtSpan(run.started_at || run.created_at, run.ended_at)],
                  ['Updated', live ? 'live' : updated ? agoMs(updated) : '—'],
                  ['Run dir', run.run_dir || '—'],
                ].map(([k, v]) => (
                  <div key={k} className="min-w-0">
                    <div className="text-[10px] font-semibold uppercase tracking-wider text-faint">{k}</div>
                    <div className="mt-0.5 truncate font-mono text-muted" title={String(v)}>{String(v)}</div>
                  </div>
                ))}
                {run.error && (
                  <div className="col-span-full rounded-lg border border-danger/25 bg-danger-soft px-3 py-2 text-xs text-danger">{String(run.error)}</div>
                )}
              </section>

              <section>
                <h3 className="label">Log</h3>
                <LogView log={log} height="42vh" />
              </section>

              <section>
                <h3 className="label">Events <span className="ml-1 font-normal text-faint">{events.length}</span></h3>
                <div className="max-h-60 overflow-auto overscroll-contain rounded-xl border border-line bg-sunken/50 p-3">
                  <EventList events={events} />
                </div>
              </section>

              <section>
                <h3 className="label">Artifacts</h3>
                <ArtifactsList runId={runId} />
              </section>
            </div>
          )}
        </div>
      </aside>
    </div>
  )
}

export default function Runs() {
  const [filter, setFilter] = useState('all')
  const [runs, setRuns] = useState(null)
  const [err, setErr] = useState(null)
  const [params, setParams] = useSearchParams()
  const sel = params.get('run')
  const setSel = (id) => {
    const next = new URLSearchParams(params)
    if (id) next.set('run', id); else next.delete('run')
    setParams(next, { replace: !id })
  }
  const [q, setQ] = useState('')
  const [comp, setComp] = useState('')
  const [limit, setLimit] = useState(PAGE_SIZE)
  const [attempt, setAttempt] = useState(0)
  const searchRef = useRef(null)
  useSlashFocus(searchRef)

  useEffect(() => {
    let active = true
    let busy = false
    const load = async () => {
      if (busy) return
      busy = true
      try {
        const next = await api.runs(filter === 'all' ? undefined : filter)
        if (active) { setRuns(next); setErr(null) }
      } catch (nextError) { if (active) setErr(nextError) }
      finally { busy = false }
    }
    setRuns(null)
    setLimit(PAGE_SIZE)
    load()
    const t = setInterval(load, 8000)
    return () => { active = false; clearInterval(t) }
  }, [filter, attempt])
  useEffect(() => onTokenChanged(() => setAttempt((n) => n + 1)), [])
  useEffect(() => { document.title = 'Runs · tezcatlipoca' }, [])

  const comps = useMemo(() => [...new Set((runs || []).map((r) => r.comp_id))].sort(), [runs])
  const stateCounts = useMemo(() => {
    if (filter !== 'all' || !runs) return null
    const counts = { all: runs.length }
    for (const r of runs) counts[r.state] = (counts[r.state] || 0) + 1
    return counts
  }, [runs, filter])

  const filtered = useMemo(() => {
    const parts = parseSearchQuery(q)
    return (runs || []).filter((r) =>
      (!comp || r.comp_id === comp)
      && (!parts.length || matchesSearchRun(r, parts)))
  }, [runs, q, comp])

  const groups = useMemo(() => collapseRuns(filtered), [filtered])
  const visibleGroups = groups.slice(0, limit)

  return (
    <main className="page-shell">
      <TopNav />
      <PageHeader
        title="Runs"
        sub="Every deploy, plan, verify, scrim, redeploy, and teardown executed by this dashboard."
        actions={runs && (
          <span className="text-xs text-faint tabular-nums">
            {filtered.length === runs.length ? `${runs.length} runs` : `${filtered.length} of ${runs.length} runs`}
          </span>
        )}
      />

      <Card className="rise rise-1 mb-5 flex flex-wrap items-center justify-between gap-3 px-3.5 py-2.5">
        <div className="flex flex-wrap items-center gap-1" aria-label="Filter runs by state">
          {FILTERS.map((f) => {
            const count = stateCounts?.[f]
            if (stateCounts && f !== 'all' && !count && filter !== f) return null
            return (
              <button key={f} onClick={() => setFilter(f)}
                className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-semibold capitalize transition ${
                  filter === f ? 'bg-accent-soft text-accent' : 'text-muted hover:bg-sunken hover:text-fg'
                }`}>
                {f}
                {count != null && (
                  <span className={`rounded-full px-1.5 py-0.5 text-[10px] tabular-nums ${
                    f === 'failed' && count ? 'bg-danger-soft text-danger'
                      : filter === f ? 'bg-surface/80 text-accent' : 'bg-sunken text-faint'
                  }`}>{count}</span>
                )}
              </button>
            )
          })}
        </div>
        <div className="flex w-full flex-wrap items-center gap-2 sm:w-auto">
          <select value={comp} onChange={(e) => { setComp(e.target.value); setLimit(PAGE_SIZE) }}
            className="field !w-auto !py-1.5 text-xs" aria-label="Filter by competition">
            <option value="">All competitions</option>
            {comps.map((c) => <option key={c} value={c}>{c}</option>)}
          </select>
          <SearchInput inputRef={searchRef} value={q} onChange={(v) => { setQ(v); setLimit(PAGE_SIZE) }}
            placeholder="Search or comp:id action:deploy…" hotkey="/" className="w-full sm:w-64" />
        </div>
      </Card>

      <ErrorBanner error={err} onRetry={() => { setErr(null); setAttempt((value) => value + 1) }} />

      <Card className="rise rise-2 overflow-hidden">
        {!runs && !err && <div className="flex justify-center p-10"><Spinner /></div>}
        {runs && !filtered.length && (
          <EmptyState icon="terminal" title={runs.length ? 'No matching runs' : `No ${filter === 'all' ? '' : `${filter} `}runs`}
            action={(q || comp || filter !== 'all') ? <Button onClick={() => { setQ(''); setComp(''); setFilter('all') }}>Clear filters</Button> : null}>
            {runs.length ? 'Try another search term, competition, or state filter.' : 'Runs appear here as soon as they are submitted from Live or a competition page.'}
          </EmptyState>
        )}
        {runs && filtered.length > 0 && (
          <>
            <div className="table-scroll">
              <table className="w-full min-w-[46rem] text-left">
                <thead>
                  <tr className="border-b border-line bg-sunken/40 text-[11px] font-semibold uppercase tracking-wider text-faint">
                    <th className="px-4 py-2.5">State</th>
                    <th className="px-4 py-2.5">Comp</th>
                    <th className="px-4 py-2.5">Run</th>
                    <th className="px-4 py-2.5">Action</th>
                    <th className="px-4 py-2.5">Stage</th>
                    <th className="px-4 py-2.5">Started</th>
                    <th className="px-4 py-2.5">Duration</th>
                    <th className="px-4 py-2.5">rc</th>
                    <th className="px-4 py-2.5">Verdict</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {visibleGroups.map((g, i) => (g.runs.length === 1
                    ? <Row key={g.runs[0].id} r={g.runs[0]} selected={sel === g.runs[0].id} onPick={setSel} />
                    : <GroupRow key={`${g.runs[0].id}-${i}`} g={g} selected={sel && g.runs.some((x) => x.id === sel)} onPick={setSel} />))}
                </tbody>
              </table>
            </div>
            {groups.length > limit && (
              <div className="flex items-center justify-between border-t border-line bg-sunken/20 px-4 py-3 text-xs text-faint">
                <span>Showing {visibleGroups.length} of {groups.length} rows</span>
                <Button onClick={() => setLimit((n) => n + PAGE_SIZE)} className="!py-1 text-xs">Show {Math.min(PAGE_SIZE, groups.length - limit)} more</Button>
              </div>
            )}
          </>
        )}
      </Card>
      {sel && <Drawer runId={sel} onClose={() => setSel(null)} />}
    </main>
  )
}
