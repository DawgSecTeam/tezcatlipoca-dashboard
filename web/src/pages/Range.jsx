import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, Navigate, NavLink, useParams, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import TopNav from '../components/Nav'
import Bell from '../components/Bell'
import { Button, Card, ErrorBanner, Spinner } from '../components/ui'
import { EmptyState, Icon, Logo, agoMs, copyText, fmtSpan, useConfirm, useTick, useToast } from '../components/kit'
import { ACTION_LABEL, LogTail, ResetBoxModal, StageRail, StageStrip, StatePill, stagesFor, useRunActions, useRunEvents, useRunLog } from '../components/runui'
import { parseLog, phaseMarks } from '../components/logtex'
import RangeCommandBar from '../components/RangeCommandBar'
import Diagnosis from '../components/Diagnosis'
import RunTeams, { ResetRequests } from '../components/RunTeams'
import RunInfra from '../components/RunInfra'
import Run, { Evidence, Output } from './Run'
import { detailSummary, rangeIssues, rangeTitle, shortRangeId } from '../rangeView'
import { rangeActionBody } from '../rangeModel'
import { useCompetitionData, useRangeData, useRangeDiagnosis } from '../useRangeData'

const SECTIONS = [
  ['', 'Overview', 'overview'],
  ['teams', 'Teams', 'boxes'],
  ['infrastructure', 'Infrastructure', 'cpu'],
  ['activity', 'Activity', 'terminal'],
  ['evidence', 'Evidence', 'packet'],
]
const RANGE_LABEL = { live: 'Deployed', building: 'Operating', failed: 'Deploy failed', teardown_failed: 'Teardown incomplete', retired: 'Retired' }
const RANGE_CLS = {
  live: 'bg-accent-soft text-accent', building: 'bg-accent-soft text-accent',
  failed: 'bg-danger-soft text-danger', teardown_failed: 'bg-danger-soft text-danger',
  retired: 'bg-sunken text-muted',
}
const SCORING_LABEL = { ready: 'Ready to start', running: 'Scoring', paused: 'Scoring paused', ended: 'Ended', unknown: 'Engine unreachable', deploying: 'Deploying' }

const navCls = ({ isActive }) =>
  `group flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition ${
    isActive ? 'bg-accent-soft font-semibold text-accent' : 'text-muted hover:bg-sunken hover:text-fg'
  }`

const miniCls = ({ isActive }) =>
  `rounded-md px-2 py-1 text-xs font-semibold transition ${
    isActive ? 'bg-accent-soft text-accent' : 'text-muted hover:bg-sunken hover:text-fg'
  }`

function ActionsMenu({ onDestroy }) {
  const [open, setOpen] = useState(false)
  const box = useRef(null)
  useEffect(() => {
    if (!open) return undefined
    const away = (event) => { if (!box.current?.contains(event.target)) setOpen(false) }
    const key = (event) => { if (event.key === 'Escape') setOpen(false) }
    document.addEventListener('mousedown', away)
    document.addEventListener('keydown', key)
    return () => { document.removeEventListener('mousedown', away); document.removeEventListener('keydown', key) }
  }, [open])
  return <div className="relative" ref={box}>
    <Button aria-label="More range actions" aria-expanded={open} onClick={() => setOpen((value) => !value)} className="!px-2.5 !py-1.5"><Icon name="dots" /></Button>
    {open && <div className="panel absolute right-0 z-20 mt-1.5 w-56 p-1.5 shadow-md">
      <Button variant="ghost" className="w-full !justify-start text-danger hover:!bg-danger-soft/60 hover:!text-danger" onClick={() => { setOpen(false); onDestroy() }}><Icon name="trash" />Destroy this range…</Button>
    </div>}
  </div>
}

function CopyText({ text, label = 'copy' }) {
  const toast = useToast()
  return <button type="button" className="shrink-0 text-accent hover:underline" onClick={async () => {
    if (await copyText(text)) toast('Copied')
    else toast('Copy failed', 'error')
  }}>{label}</button>
}

function OperationRow({ run, range }) {
  return <Link to={`/ranges/${range.id}/activity?operation=${run.id}`} className="flex items-center justify-between gap-3 border-t border-line py-2.5 text-sm transition first:border-0 hover:text-accent">
    <span className="min-w-0">
      <span className="block truncate font-medium">{ACTION_LABEL[run.action] || run.action}</span>
      <span className="block text-[11px] text-faint">{agoMs(run.ended_at || run.started_at || run.created_at)} · {fmtSpan(run.started_at || run.created_at, run.ended_at)}</span>
    </span>
    <StatePill state={run.state} />
  </Link>
}

function ActiveOperation({ run, range, refresh }) {
  const { pause, resume, cancel, live, held, canPause } = useRunActions(run, refresh, range)
  const log = useRunLog(run.id)
  const [events, setEvents] = useState([])
  useRunEvents(run.id, (event) => {
    if (event.kind === 'stage') {
      setEvents((old) => (old.some((item) => item.seq === event.seq)
        ? old
        : [...old, event].sort((a, b) => (a.seq || 0) - (b.seq || 0))))
    }
  })
  return <Card className="p-5">
    <div className="mb-3.5 flex flex-wrap items-center gap-2.5">
      <h2 className="text-base font-semibold">{ACTION_LABEL[run.action] || run.action} in progress</h2>
      <StatePill state={run.state} />
      <span className="text-xs text-faint">started {agoMs(run.started_at || run.created_at)} · {fmtSpan(run.started_at || run.created_at, run.ended_at)}</span>
      <Link to={`/ranges/${range.id}/activity?operation=${run.id}`} className="ml-auto text-xs font-semibold text-accent hover:underline">View output</Link>
    </div>
    <StageStrip action={run.action} stage={run.stage} state={run.state} endedAt={run.ended_at}
      stageEvents={events.filter((event) => event.kind === 'stage')} />
    {(canPause || held || live) && <div className="mt-4 flex flex-wrap gap-2">
      {canPause && <Button onClick={pause}><Icon name="pause" />Pause after this stage</Button>}
      {held && <Button variant="primary" onClick={resume}><Icon name="play" />Resume</Button>}
      {live && <Button variant="danger" onClick={cancel}>Cancel operation</Button>}
    </div>}
    {log.text && <details className="mt-3.5">
      <summary className="cursor-pointer text-xs font-medium text-muted hover:text-accent">Live output</summary>
      <div className="mt-2"><LogTail text={log.text} height="10rem" /></div>
    </details>}
  </Card>
}

function TeamsGlance({ range, summary }) {
  const teams = range.inventory?.teams || []
  const pending = new Map()
  for (const request of range.requests || []) if (request.status === 'pending') pending.set(request.team, (pending.get(request.team) || 0) + 1)
  return <Card className="overflow-hidden">
    <div className="flex items-center justify-between gap-3 px-5 py-3.5">
      <h2 className="text-sm font-semibold">Teams <span className="ml-1 font-normal text-faint">{summary.counts.teams ?? teams.length}</span></h2>
      <Link to={`/ranges/${range.id}/teams`} className="text-xs font-semibold text-accent hover:underline">Boxes & recovery</Link>
    </div>
    {!teams.length ? <p className="border-t border-line px-5 py-4 text-sm text-muted">No teams are recorded for this range.</p> : <div className="table-scroll"><table className="w-full min-w-[28rem] text-left">
      <thead><tr className="border-t border-line bg-sunken/50 text-[11px] font-semibold uppercase tracking-wider text-faint">
        <th className="px-5 py-2">Team</th><th className="px-5 py-2">Subnet</th><th className="px-5 py-2">Boxes</th><th className="px-5 py-2">Reset requests</th>
      </tr></thead>
      <tbody className="divide-y divide-line">{teams.map((team) => {
        const waiting = pending.get(team.key) || pending.get(team.identifier) || 0
        return <tr key={team.key} className="text-sm transition hover:bg-sunken/40">
          <td className="px-5 py-2.5 font-mono">{team.key}{team.identifier && <span className="ml-2 text-xs text-faint">{team.identifier}</span>}</td>
          <td className="px-5 py-2.5 font-mono text-xs text-muted">{team.subnet || '—'}</td>
          <td className="px-5 py-2.5 tabular-nums text-muted">{(team.boxes || []).length}</td>
          <td className="px-5 py-2.5">{waiting ? <span className="chip bg-danger-soft text-danger">{waiting} pending</span> : <span className="text-xs text-faint">—</span>}</td>
        </tr>
      })}</tbody>
    </table></div>}
  </Card>
}

function RangeFacts({ range, summary }) {
  const origin = range.runs.find((run) => run.id === range.deploy_run_id)
  const platform = summary.platform || 'proxmox'
  const gcp = summary.gcp
  const facts = [
    [range.state === 'building' ? 'Deploy started' : range.deploy_failed ? 'Deploy failed' : 'Deployed', range.deployed_at || origin?.created_at ? agoMs(range.deployed_at || origin?.created_at) : '—'],
    ['Deployed by', range.deploy_run_id ? <Link to={`/ranges/${range.id}/activity?operation=${range.deploy_run_id}`} className="text-accent hover:underline">{range.deploy_run_id}</Link> : '—'],
    ['Platform', platform === 'gcp' ? 'Google Cloud' : 'Proxmox'],
    ['Engine ref', range.engine_ref || '—'],
    ['Engine IP', summary.engine_ip || '—'],
    ...(platform === 'gcp'
      ? [['Zone', gcp?.zone || summary.nodes.join(', ') || '—'],
         ['Project', gcp?.project || '—']]
      : [['Nodes', summary.nodes.join(', ') || '—']]),
    ['Recorded', `${summary.counts.teams ?? '—'} teams · ${summary.counts.boxes ?? '—'} boxes · ${summary.counts.networks ?? '—'} networks`],
    ['Workspace', <span className="inline-flex max-w-full items-center gap-2"><span className="min-w-0 break-all">{range.key}</span><CopyText text={range.key} /></span>],
  ]
  return <Card className="p-5">
    <div className="mb-3 flex items-center justify-between">
      <h2 className="text-sm font-semibold">Range</h2>
      <Link to={`/ranges/${range.id}/infrastructure`} className="text-xs font-semibold text-accent hover:underline">Infrastructure</Link>
    </div>
    <dl className="divide-y divide-line/60 text-sm">{facts.map(([label, value]) => <div key={label} className="grid grid-cols-[6rem_minmax(0,1fr)] gap-2 py-1.5 first:pt-0 last:pb-0">
      <dt className="text-xs text-faint">{label}</dt><dd className="min-w-0 break-words font-mono text-xs text-muted">{value}</dd>
    </div>)}</dl>
  </Card>
}

function StudentPortal({ range }) {
  const [view, setView] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  useEffect(() => {
    let active = true
    api.studentPortal(range.id).then((data) => { if (active) setView(data) })
      .catch((err) => { if (active) setError(err) })
    return () => { active = false }
  }, [range.id, range.state])

  if (range.state !== 'live' && !view?.published) return null
  const change = async () => {
    setBusy(true)
    setError(null)
    try { setView(await api.setStudentPortal(range.id, !view.published)) }
    catch (err) { setError(err) }
    finally { setBusy(false) }
  }
  return <Card className="space-y-2 p-5">
    <div className="flex items-center justify-between gap-3">
      <h2 className="text-sm font-semibold">Public student portal</h2>
      <Button role="switch" aria-label="Public student portal" aria-checked={!!view?.published}
        onClick={change} disabled={busy || !(view?.available || view?.published)}>
        {view?.published ? 'Published' : 'Unpublished'}
      </Button>
    </div>
    <ErrorBanner error={error} />
    {view?.url && (view.url.startsWith('/')
      ? <p className="text-sm text-muted">Public path: <code>{view.url}</code></p>
      : <a href={view.url} target="_blank" rel="noreferrer" className="text-sm text-accent hover:underline">Open student portal ↗</a>)}
    {view && !view.available && !view.published && <p className="text-xs text-muted">Public access is unavailable for this range.</p>}
  </Card>
}

function RangeOverview({ range, competition, onSubmitted, refresh, disabled, onDestroyLeftovers }) {
  const summary = detailSummary(range)
  const issues = rangeIssues(summary).filter((issue) => issue.kind !== 'requests')
  const diagnosis = useRangeDiagnosis(range.id)
  const diagnosed = diagnosis && ['error', 'warning'].includes(diagnosis.severity)
  return <div className="space-y-5">
    <RangeCommandBar range={range} competition={competition} onSubmitted={onSubmitted} disabled={disabled} />

    <div className="range-overview">
      <div className="min-w-0 space-y-5">
        {range.state === 'failed' && range.has_recorded_vms && (
          <section role="alert" className="rounded-2xl border border-danger/30 bg-danger-soft p-5">
            <h2 className="flex items-center gap-2 text-sm font-semibold text-danger"><Icon name="warn" />This failed deploy still holds its VMs and bridge</h2>
            <p className="mt-2 text-sm leading-relaxed">
              The estate document records infrastructure the deploy never finished building, and those
              leftovers are what every later deploy collides with at preflight (“vmid collisions”,
              “bridge collisions”) — no amount of free capacity or template syncing changes that.
              Destroying this range reclaims exactly what the failed deploy created.
            </p>
            <Button variant="danger" className="mt-3.5" onClick={onDestroyLeftovers}><Icon name="trash" />Destroy this range to reclaim them</Button>
          </section>
        )}
        {diagnosed ? <Diagnosis diagnosis={diagnosis} /> : !!issues.length && <section className="rounded-2xl border border-danger/25 bg-danger-soft p-5" aria-label="Attention needed">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-danger"><Icon name="warn" />Attention needed</h2>
          <ul className="mt-2.5 space-y-2.5">{issues.map((issue, index) => <li key={`${issue.kind}-${index}`} className="flex flex-wrap items-baseline justify-between gap-2 text-sm leading-relaxed">
            <span>{issue.message}</span>
            <Link to={`/ranges/${range.id}/${issue.run_id ? `activity?operation=${issue.run_id}` : 'infrastructure'}`} className="shrink-0 text-xs font-semibold text-danger underline underline-offset-4">{issue.run_id ? 'View output' : 'Inspect infrastructure'}</Link>
          </li>)}</ul>
        </section>}
        {summary.pending_requests > 0 && <ResetRequests key={range.key} rangeKey={range.key} rangeId={range.id} disabled={disabled} onSubmitted={onSubmitted} pendingOnly />}
        {summary.active_runs.map((run) => <ActiveOperation key={run.id} run={run} range={range} refresh={refresh} />)}
        <TeamsGlance range={range} summary={summary} />
      </div>
      <aside className="min-w-0 space-y-5 xl:sticky xl:top-6">
        <StudentPortal key={range.id} range={range} />
        <RangeFacts range={range} summary={summary} />
        <Card className="p-5">
          <div className="mb-1.5 flex items-center justify-between">
            <h2 className="text-sm font-semibold">Recent activity</h2>
            <Link to={`/ranges/${range.id}/activity`} className="text-xs font-semibold text-accent hover:underline">All {range.runs.length}</Link>
          </div>
          {range.runs.length ? range.runs.slice(0, 5).map((run) => <OperationRow key={run.id} run={run} range={range} />) : <p className="text-sm text-muted">No operations recorded.</p>}
        </Card>
      </aside>
    </div>
  </div>
}

function OperationDetail({ run, range, refresh }) {
  const [events, setEvents] = useState([])
  const [eventError, setEventError] = useState(null)
  const [failure, setFailure] = useState(null)
  const [logFocus, setLogFocus] = useState(null)
  const log = useRunLog(run.id)
  const { pause, resume, cancel, live, held, canPause } = useRunActions(run, refresh, range)
  const stream = useRunEvents(run.id, (event) => {
    setEvents((old) => old.some((item) => item.seq === event.seq) ? old : [...old, event].sort((a, b) => a.seq - b.seq))
    if (event.kind === 'lifecycle') refresh()
  })
  useEffect(() => {
    let active = true
    api.runEvents(run.id).then((response) => { if (active) setEvents((old) => [...new Map([...response.events, ...old].map((event) => [event.seq, event])).values()].sort((a, b) => a.seq - b.seq)) }).catch((error) => { if (active) setEventError(error) })
    return () => { active = false }
  }, [run.id])
  useEffect(() => {
    let active = true
    setFailure(run.error || null)
    if (!run.error) api.run(run.id).then((record) => { if (active) setFailure(record?.error || null) }).catch(() => {})
    return () => { active = false }
  }, [run.id, run.error])
  const phaseLines = useMemo(() => {
    const map = {}
    for (const m of phaseMarks(parseLog(log.text))) map[Number(m.n)] = m.line + 1
    return map
  }, [log.text])
  const multiStage = stagesFor(run.action).length > 1

  return (
    <div className="grid grid-cols-1 items-start gap-5 xl:grid-cols-[260px_minmax(0,1fr)]">
      <div className="space-y-3">
        <StageRail run={run} events={events} phaseLines={phaseLines}
          onJumpPhase={(line) => setLogFocus({ line, at: Date.now() })} />
        <ErrorBanner error={eventError} />
      </div>
      <Card className="p-4 sm:p-5">
        <div className="mb-3.5 flex flex-wrap items-center justify-between gap-2.5 border-b border-line pb-3">
          <div className="flex min-w-0 flex-wrap items-center gap-2">
            <h3 className="text-base font-semibold">{ACTION_LABEL[run.action] || run.action}</h3>
            <StatePill state={run.state} />
            <span className="font-mono text-xs text-faint">{run.id}</span>
            <span className="text-xs text-faint">· {agoMs(run.started_at || run.created_at)}</span>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {canPause && <Button onClick={pause} className="!py-1.5 text-xs"><Icon name="pause" />Pause after stage</Button>}
            {held && <Button variant="primary" onClick={resume} className="!py-1.5 text-xs"><Icon name="play" />Resume</Button>}
            {live && <Button variant="danger" onClick={cancel} className="!py-1.5 text-xs">Cancel</Button>}
            <span className="text-[11px] text-faint">{stream.live ? 'Live' : 'Polling'}</span>
          </div>
        </div>
        {failure && (
          <div className="mb-3.5 rounded-xl border border-danger/25 bg-danger-soft px-4 py-2.5 text-xs leading-relaxed text-danger" role="alert">
            <b className="font-semibold">Failure:</b> <span className="break-words">{String(failure)}</span>
          </div>
        )}
        <Output log={log} height="68vh" showPhases={!multiStage} focus={logFocus} />
      </Card>
    </div>
  )
}

function RangeActivity({ range, refresh }) {
  const [search, setSearch] = useSearchParams()
  const runs = range.runs || []
  const requested = search.get('operation')
  const selected = runs.find((run) => run.id === requested) || (!requested ? runs.find((run) => ['queued', 'running', 'pausing', 'paused'].includes(run.state)) || runs[0] : null)
  return (
    <div className="space-y-4">
      {runs.length > 1 && (
        <div className="flex items-center gap-1.5 overflow-x-auto pb-1" role="region" aria-label="Select operation">
          {runs.map((run) => {
            const active = selected?.id === run.id
            const dotCls = run.state === 'failed' || run.state === 'cancelled' ? 'bg-danger'
              : ['running', 'queued', 'pausing', 'paused'].includes(run.state) ? 'animate-pulse bg-accent'
                : run.state === 'succeeded' ? 'bg-accent' : 'bg-faint/50'
            return (
              <button key={run.id} type="button" onClick={() => setSearch({ operation: run.id })} aria-pressed={active}
                className={`inline-flex shrink-0 items-center gap-2 rounded-lg border px-3 py-1.5 text-xs transition ${
                  active ? 'border-accent/40 bg-accent-soft font-semibold text-accent' : 'border-line bg-surface text-muted hover:bg-sunken hover:text-fg'
                }`}>
                <span className={`h-1.5 w-1.5 shrink-0 rounded-full ${dotCls}`} />
                <span>{ACTION_LABEL[run.action] || run.action}</span>
                <span className="font-mono text-[11px] text-faint">{agoMs(run.created_at)}</span>
              </button>
            )
          })}
        </div>
      )}
      {selected ? <OperationDetail key={selected.id} run={selected} range={range} refresh={refresh} /> : <ErrorBanner error={new Error(requested ? 'This operation does not belong to this range.' : 'No operations recorded.')} />}
    </div>
  )
}

function RangeSidebar({ range, summary, competition, activeRun, section }) {
  const view = competition.view
  const noEngine = range.has_recorded_vms === false && range.state !== 'building'
  const scoringState = view?.state
  const round = view?.engine?.last_round?.ID
  const stateLabel = range.state === 'retired' ? RANGE_LABEL.retired
    : ['failed', 'teardown_failed'].includes(range.state) ? RANGE_LABEL[range.state]
      : range.deploy_failed ? 'Deploy failed'
        : RANGE_LABEL[range.state] || range.state
  const stateCls = range.state === 'retired' ? RANGE_CLS.retired
    : ['failed', 'teardown_failed'].includes(range.state) ? RANGE_CLS[range.state]
      : range.deploy_failed ? RANGE_CLS.failed
        : RANGE_CLS[range.state] || 'bg-sunken text-muted'

  return (
    <aside className="flex w-full shrink-0 flex-col border-b border-edge bg-surface lg:h-full lg:w-64 lg:border-b-0 lg:border-r">
      {/* Brand + global navigation (matches CompLayout shell) */}
      <div className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
        <Link to="/" className="flex items-center gap-2 text-fg transition hover:opacity-85" title="Active ranges">
          <Logo className="h-5 w-5" />
          <span className="text-sm font-semibold tracking-tight">tezcatlipoca</span>
        </Link>
        <Bell />
      </div>

      <div className="border-b border-line px-3 py-2.5">
        <nav className="mb-2.5 flex items-center gap-1" aria-label="Sections">
          <NavLink to="/" end className={miniCls}>Live</NavLink>
          <NavLink to="/runs" className={miniCls}>Runs</NavLink>
          <NavLink to="/comps" className={miniCls}>Comps</NavLink>
        </nav>

        <Link to="/" className="mb-2 inline-flex items-center gap-1 text-[11px] font-medium text-faint transition hover:text-accent">
          <Icon name="back" className="h-3 w-3" />Active ranges
        </Link>
        <div className="flex items-start justify-between gap-2">
          <h1 className="display min-w-0 break-words text-xl leading-tight">{rangeTitle(range)}</h1>
          <span className={`chip shrink-0 px-2 py-0.5 ${stateCls}`}>{stateLabel}</span>
        </div>
        <div className="mt-1.5 space-y-0.5 font-mono text-[11px] text-faint">
          <div className="truncate" title={shortRangeId(range)}>{shortRangeId(range)}</div>
          <div className="flex flex-wrap items-center gap-x-2">
            {summary.engine_ip && <span className="text-muted">{summary.engine_ip}</span>}
            <span className="uppercase">{summary.platform === 'gcp' ? 'GCP' : 'Proxmox'}</span>
          </div>
        </div>
        {range.comp_defined !== false && (
          <Link to={`/c/${range.comp_id}`} className="mt-2 inline-block text-xs font-medium text-accent hover:underline">
            Edit competition definition ↗
          </Link>
        )}
      </div>

      {/* Section navigation */}
      <nav className="flex gap-1 overflow-x-auto p-2.5 lg:flex-1 lg:flex-col lg:overflow-y-auto" aria-label="Range sections">
        {SECTIONS.map(([path, label, icon]) => (
          <NavLink key={path} end to={`/ranges/${range.id}${path ? `/${path}` : ''}`} className={navCls}>
            <Icon name={icon} className="h-4 w-4 shrink-0" />
            <span className="whitespace-nowrap">{label}</span>
            {path === 'teams' && summary.pending_requests > 0 && (
              <span className="chip ml-auto bg-danger-soft text-danger">{summary.pending_requests}</span>
            )}
            {path === 'activity' && range.runs.length > 0 && (
              <span className="ml-auto font-mono text-[11px] text-faint">{range.runs.length}</span>
            )}
          </NavLink>
        ))}
      </nav>

      {/* Persistent live status footer in the rail: on non-Overview tabs shows scoring/op status; on Overview shows counts */}
      <div className="hidden border-t border-line px-4 py-3 text-xs lg:block">
        {activeRun ? (
          <Link to={`/ranges/${range.id}/activity?operation=${activeRun.id}`} className="flex items-center gap-2 font-medium text-accent hover:underline">
            <span className="h-2 w-2 shrink-0 animate-pulse rounded-full bg-accent" />
            <span className="min-w-0 truncate">{ACTION_LABEL[activeRun.action] || activeRun.action} · {activeRun.state}</span>
          </Link>
        ) : section !== '' && view && !noEngine && range.state !== 'retired' ? (
          <div className="flex items-center justify-between gap-2 text-muted">
            <span className="flex items-center gap-1.5 font-medium">
              <span className={`h-2 w-2 rounded-full ${scoringState === 'running' ? 'animate-pulse bg-accent' : scoringState === 'unknown' ? 'bg-danger' : 'bg-faint/50'}`} />
              {SCORING_LABEL[scoringState] || scoringState || '—'}
            </span>
            {round > 0 && <span className="font-mono text-[11px] text-faint">rd {round}</span>}
          </div>
        ) : (
          <span className="font-mono text-[11px] text-faint">
            {summary.counts.teams ?? 0} {summary.counts.teams === 1 ? 'team' : 'teams'} · {summary.counts.boxes ?? 0} {summary.counts.boxes === 1 ? 'box' : 'boxes'}
          </span>
        )}
      </div>
    </aside>
  )
}

export default function Range() {
  const { rangeId, '*': section = '' } = useParams()
  const { data: range, error, refresh } = useRangeData(rangeId)
  const [competitionRevision, setCompetitionRevision] = useState(0)
  const competition = useCompetitionData(range?.state === 'retired' ? null : range?.key, competitionRevision)
  const [submitted, setSubmitted] = useState(null)
  const [pending, setPending] = useState(false)
  const [reset, setReset] = useState(false)
  const toast = useToast()
  const confirm = useConfirm()
  useTick(10000)
  const reload = () => { refresh(); setCompetitionRevision((value) => value + 1) }
  const onSubmitted = (run) => { if (run?.id) setSubmitted(run); reload() }
  useEffect(() => { setSubmitted(null); setReset(false) }, [rangeId])
  useEffect(() => { document.title = range ? `${rangeTitle(range)} · ${shortRangeId(range)} · tezcatlipoca` : 'Range · tezcatlipoca' }, [range])
  if (!range) return <main className="range-container"><TopNav /><Link to="/" className="text-sm text-accent hover:underline">← Active ranges</Link><div className="mt-6">{error ? <ErrorBanner error={error} onRetry={refresh} /> : <div className="flex items-center gap-3 py-12 text-sm text-muted"><Spinner />Loading range…</div>}</div></main>
  const summary = detailSummary(range)
  const origin = range.runs.find((run) => run.id === range.deploy_run_id) || range.runs[0]
  const scopedInventory = { ...range.inventory, range: { ...range.inventory?.range, ...range, inventory: undefined, runs: undefined, requests: undefined } }
  const retired = range.state === 'retired'
  const kept = range.kept_templates || []
  const reclaimable = !!range.reclaimable_templates
  const settled = range.settled !== undefined
    ? !!range.settled
    : !summary.active_runs.some((run) => run.action !== 'scrim')
  const missingIdentity = !range.comp_id || !range.engine_ref
  const usable = !retired && !pending && !error && settled && !missingIdentity
  const deployBuilt = range.deploy_phase != null
    ? range.deploy_phase >= 4
    : !range.deploy_failed && range.state !== 'failed'
  const notBuiltReason = `This range's deploy never reached phase 4 (the golden set)${range.deploy_phase != null ? ` — it stopped at phase ${range.deploy_phase}` : ''}: there are no boxes to verify or reset. Redeploy first; destroy any leftovers the failed build recorded.`
  const holdingLeftovers = range.state === 'failed' && !!range.has_recorded_vms
  const canDestroy = !pending && !error && (!retired || reclaimable)
  const activeRun = summary.active_runs[0]
  const teardownIssue = rangeIssues(summary).some((issue) => issue.kind === 'teardown')
  const submit = async (action) => {
    if (action === 'destroy' ? !canDestroy : !usable) return
    if (action === 'destroy' && !(await confirm({ title: `Destroy range ${shortRangeId(range)}?`, body: reclaimable
      ? `Reclaims this competition's kept templates still recorded by this retired range${kept.length ? ` (vmids ${kept.map((t) => t.vmid).join(', ')})` : ''}. Other ranges of this competition are not targeted.`
      : `Removes infrastructure owned by this range of ${rangeTitle(range)}. Other ranges of this competition are not targeted. Review active operations before continuing.`, danger: true, confirm: 'Destroy this range' }))) return
    setPending(true)
    try { const created = await api.submitRun(rangeActionBody(range, action)); onSubmitted(created); toast(`Operation ${created.id} submitted`) }
    catch (err) { toast(err.message, 'error') }
    finally { setPending(false) }
  }
  const currentSection = SECTIONS.find(([path]) => path === section)
  if (!currentSection) return <Navigate to={`/ranges/${rangeId}`} replace />

  return (
    <div className="flex min-h-screen flex-col lg:h-screen lg:flex-row">
      <RangeSidebar range={range} summary={summary} competition={competition} activeRun={activeRun} section={section} />
      <main className="min-w-0 flex-1 overflow-auto">
        {/* Single slim workspace top bar: current section title + range actions */}
        <header className="sticky top-0 z-10 flex flex-wrap items-center justify-between gap-3 border-b border-line bg-bg/90 px-5 py-3 backdrop-blur-sm lg:px-8">
          <div className="flex items-center gap-2.5">
            <Icon name={currentSection[2]} className="h-4 w-4 text-faint" />
            <h2 className="text-base font-semibold tracking-tight">{currentSection[1]}</h2>
            {section === 'activity' && <span className="text-xs text-faint">{range.runs.length} operation{range.runs.length === 1 ? '' : 's'}</span>}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button onClick={() => submit('verify')} disabled={!usable || !deployBuilt} title={!deployBuilt ? notBuiltReason : undefined} className="!py-1.5 text-xs"><Icon name="check" className="h-3.5 w-3.5" />Verify range</Button>
            <Button onClick={() => setReset(true)} disabled={!usable || !deployBuilt || !range.inventory?.teams?.length} title={!deployBuilt ? notBuiltReason : undefined} className="!py-1.5 text-xs"><Icon name="box" className="h-3.5 w-3.5" />Reset a box</Button>
            {canDestroy && (holdingLeftovers
              ? <Button variant="danger" onClick={() => submit('destroy')} disabled={pending || !!error} className="!py-1.5 text-xs"><Icon name="trash" className="h-3.5 w-3.5" />Destroy leftover VMs</Button>
              : <ActionsMenu onDestroy={() => submit('destroy')} />)}
          </div>
        </header>

        <div className="mx-auto max-w-[1260px] p-5 lg:px-8 lg:py-6">
          <ErrorBanner error={error} onRetry={reload} />
          {submitted && <div role="status" className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-accent/25 bg-accent-soft px-4 py-2 text-sm">
            <span>Submitted <span className="font-mono text-xs">{submitted.id}</span></span>
            <Link className="font-semibold text-accent hover:underline" to={`/ranges/${range.id}/activity?operation=${submitted.id}`}>View operation</Link>
          </div>}

          {section === '' && <RangeOverview range={range} competition={competition} onSubmitted={onSubmitted} refresh={reload} disabled={!usable} onDestroyLeftovers={() => submit('destroy')} />}
          {section === 'teams' && <RunTeams run={origin} inventory={scopedInventory} disabled={!usable} onSubmitted={onSubmitted} showMachines={false} />}
          {section === 'infrastructure' && <RunInfra run={origin} inventory={scopedInventory} teardownFailed={teardownIssue} />}
          {section === 'activity' && <RangeActivity range={range} refresh={reload} />}
          {section === 'evidence' && <Evidence runId={origin.id} range={range} />}
        </div>

        <ResetBoxModal open={reset} onClose={() => setReset(false)} run={origin} range={range} teams={range.inventory?.teams} onSubmitted={onSubmitted} disabled={!usable || !deployBuilt} />
      </main>
    </div>
  )
}

export function LegacyRun() {
  const { run: runId, '*': section } = useParams()
  const redirect = ['teams', 'infrastructure', 'evidence'].includes(section)
  const [state, setState] = useState({ runId, rangeId: null, error: null })
  useEffect(() => {
    if (!redirect) return
    let active = true
    api.runInventory(runId).then((data) => { if (active) setState({ runId, rangeId: data.range?.id, error: null }) }).catch((error) => { if (active) setState({ runId, error }) })
    return () => { active = false }
  }, [runId, redirect])
  if (!redirect) return <Run />
  if (state.runId !== runId || (!state.rangeId && !state.error)) return <Spinner />
  if (state.error) return <ErrorBanner error={state.error} />
  return <Navigate to={`/ranges/${state.rangeId}/${section}`} replace />
}
