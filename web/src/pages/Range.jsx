import { useEffect, useRef, useState } from 'react'
import { Link, Navigate, NavLink, useParams, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import TopNav from '../components/Nav'
import { Button, Card, ErrorBanner, Spinner } from '../components/ui'
import { EmptyState, Icon, agoMs, copyText, fmtSpan, useConfirm, useTick, useToast } from '../components/kit'
import { ACTION_LABEL, LogTail, ResetBoxModal, StageStrip, StatePill, useRunActions, useRunEvents, useRunLog } from '../components/runui'
import RangeCommandBar from '../components/RangeCommandBar'
import Diagnosis from '../components/Diagnosis'
import RunTeams, { ResetRequests } from '../components/RunTeams'
import RunInfra from '../components/RunInfra'
import Run, { Evidence, Output, Timeline } from './Run'
import { detailSummary, rangeIssues, rangeTitle, shortRangeId } from '../rangeView'
import { rangeActionBody } from '../rangeModel'
import { useCompetitionData, useRangeData, useRangeDiagnosis } from '../useRangeData'

const SECTIONS = [['', 'Overview', 'overview'], ['teams', 'Teams', 'boxes'], ['infrastructure', 'Infrastructure', 'cpu'], ['activity', 'Activity', 'terminal'], ['evidence', 'Evidence', 'packet']]
const RANGE_LABEL = { live: 'Deployed', building: 'Operating', failed: 'Deploy failed', teardown_failed: 'Teardown incomplete', retired: 'Retired' }
const RANGE_CLS = {
  live: 'bg-accent-soft text-accent', building: 'bg-accent-soft text-accent',
  failed: 'bg-danger-soft text-danger', teardown_failed: 'bg-danger-soft text-danger',
  retired: 'bg-sunken text-muted',
}

// The range's less-common actions. A native <details> stays open on Escape and its popover
// covers the identity row, so it is driven by state and closes on Escape/outside click.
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
    <Button aria-label="More range actions" aria-expanded={open} onClick={() => setOpen((value) => !value)}><Icon name="dots" /></Button>
    {open && <div className="absolute right-0 z-20 mt-2 w-60 rounded-xl border border-line bg-bg p-2 shadow-tile">
      <Button variant="ghost" className="w-full !justify-start text-danger" onClick={() => { setOpen(false); onDestroy() }}><Icon name="trash" />Destroy this range…</Button>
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
  return <Link to={`/ranges/${range.id}/activity?operation=${run.id}`} className="flex items-center justify-between gap-3 border-t border-line py-2.5 text-sm first:border-0 hover:text-accent">
    <span className="min-w-0">
      <span className="font-medium">{ACTION_LABEL[run.action] || run.action}</span>
      <span className="block text-[11px] text-faint">{agoMs(run.ended_at || run.started_at || run.created_at)} · {fmtSpan(run.started_at || run.created_at, run.ended_at)}</span>
    </span>
    <StatePill state={run.state} />
  </Link>
}

// An in-flight operation, with its own controls and a collapsible live tail, so a held
// deploy can be resumed from the overview without leaving for the Activity tab.
function ActiveOperation({ run, range, refresh }) {
  const { pause, resume, cancel, live, held, canPause } = useRunActions(run, refresh, range)
  const log = useRunLog(run.id)
  // The strip must follow the STAGE EVENTS, not the record's `stage` string: the chip sat
  // at "1/8 · Cleanup" for twelve minutes while the driver log was two phases further on
  // (2026-11-06 audit). The events endpoint/SSE stream is the wire truth.
  const [events, setEvents] = useState([])
  useRunEvents(run.id, (event) => {
    if (event.kind === 'stage') {
      setEvents((old) => (old.some((item) => item.seq === event.seq)
        ? old
        : [...old, event].sort((a, b) => (a.seq || 0) - (b.seq || 0))))
    }
  })
  return <Card className="p-5 sm:p-6">
    <div className="mb-4 flex flex-wrap items-center gap-3">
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
    {log.text && <details className="mt-4">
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
    <div className="flex items-center justify-between gap-3 px-5 py-4">
      <h2 className="text-base font-semibold">Teams <span className="font-normal text-faint">{summary.counts.teams ?? teams.length}</span></h2>
      <Link to={`/ranges/${range.id}/teams`} className="text-xs font-medium text-accent">Boxes & recovery</Link>
    </div>
    {!teams.length ? <p className="px-5 pb-4 text-sm text-muted">No teams are recorded for this range.</p> : <div className="overflow-x-auto"><table className="w-full min-w-[28rem] text-left">
      <thead><tr className="border-t border-line text-[11px] font-semibold uppercase tracking-wider text-faint">
        <th className="px-5 py-2">Team</th><th className="px-5 py-2">Subnet</th><th className="px-5 py-2">Boxes</th><th className="px-5 py-2">Reset requests</th>
      </tr></thead>
      <tbody className="divide-y divide-line">{teams.map((team) => {
        const waiting = pending.get(team.key) || pending.get(team.identifier) || 0
        return <tr key={team.key} className="text-sm">
          <td className="px-5 py-2 font-mono">{team.key}{team.identifier && <span className="ml-2 text-xs text-faint">{team.identifier}</span>}</td>
          <td className="px-5 py-2 font-mono text-xs text-muted">{team.subnet || '—'}</td>
          <td className="px-5 py-2 tabular-nums text-muted">{(team.boxes || []).length}</td>
          <td className="px-5 py-2">{waiting ? <span className="chip bg-danger-soft text-danger">{waiting} pending</span> : <span className="text-xs text-faint">—</span>}</td>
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
    // "Deployed" is only true once something is up; a range still building has started its
    // deploy run, and the range page claimed it had deployed 5 minutes ago.
    [range.state === 'building' ? 'Deploy started' : range.deploy_failed ? 'Deploy failed' : 'Deployed', range.deployed_at || origin?.created_at ? agoMs(range.deployed_at || origin?.created_at) : '—'],
    ['Deployed by', range.deploy_run_id ? <Link to={`/ranges/${range.id}/activity?operation=${range.deploy_run_id}`} className="text-accent hover:underline">{range.deploy_run_id}</Link> : '—'],
    ['Platform', platform === 'gcp' ? 'Google Cloud' : 'Proxmox'],
    ['Engine ref', range.engine_ref || '—'],
    ['Engine IP', summary.engine_ip || '—'],
    // A gcp range lives in one project/zone and has no Proxmox nodes to name.
    ...(platform === 'gcp'
      ? [['Zone', gcp?.zone || summary.nodes.join(', ') || '—'],
         ['Project', gcp?.project || '—']]
      : [['Nodes', summary.nodes.join(', ') || '—']]),
    ['Recorded', `${summary.counts.teams ?? '—'} teams · ${summary.counts.boxes ?? '—'} boxes · ${summary.counts.networks ?? '—'} networks`],
    // The workspace path is the operator's handle on this range everywhere else (logs,
    // commands, the evidence dir): it belongs with the range's facts, not in a debug strip
    // under the competition controls.
    ['Workspace', <span className="inline-flex max-w-full items-center gap-2"><span className="min-w-0 break-all">{range.key}</span><CopyText text={range.key} /></span>],
  ]
  return <Card className="p-5">
    <div className="mb-3 flex items-center justify-between"><h2 className="text-base font-semibold">Range</h2><Link to={`/ranges/${range.id}/infrastructure`} className="text-xs font-medium text-accent">Infrastructure</Link></div>
    <dl className="space-y-2 text-sm">{facts.map(([label, value]) => <div key={label} className="grid grid-cols-[6.5rem_minmax(0,1fr)] gap-2">
      <dt className="text-xs text-faint">{label}</dt><dd className="min-w-0 break-words font-mono text-xs text-muted">{value}</dd>
    </div>)}</dl>
  </Card>
}

function RangeOverview({ range, onSubmitted, refresh, disabled, onDestroyLeftovers }) {
  const summary = detailSummary(range)
  const issues = rangeIssues(summary).filter((issue) => issue.kind !== 'requests')
  // The server's verdict supersedes the client heuristic whenever it names a real problem:
  // it carries the failing line and the next step, which `rangeIssues` can only paraphrase
  // from the run record. While it loads (or for info-only findings the page already shows
  // elsewhere) the heuristic keeps the section populated.
  const diagnosis = useRangeDiagnosis(range.id)
  const diagnosed = diagnosis && ['error', 'warning'].includes(diagnosis.severity)
  return <div className="range-overview">
    <div className="min-w-0 space-y-6">
      {range.state === 'failed' && range.has_recorded_vms && (
        <section role="alert" className="rounded-2xl border border-danger/30 bg-danger-soft p-5 sm:p-6">
          <h2 className="flex items-center gap-2 text-sm font-semibold text-danger"><Icon name="warn" />This failed deploy still holds its VMs and bridge</h2>
          <p className="mt-3 text-sm leading-relaxed">
            The estate document records infrastructure the deploy never finished building, and those
            leftovers are what every later deploy collides with at preflight (“vmid collisions”,
            “bridge collisions”) — no amount of free capacity or template syncing changes that.
            Destroying this range reclaims exactly what the failed deploy created.
          </p>
          <Button variant="danger" className="mt-4" onClick={onDestroyLeftovers}><Icon name="trash" />Destroy this range to reclaim them</Button>
        </section>
      )}
      {diagnosed ? <Diagnosis diagnosis={diagnosis} /> : !!issues.length && <section className="rounded-2xl border border-danger/20 bg-danger-soft p-5 sm:p-6" aria-label="Attention needed">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-danger"><Icon name="warn" />Attention needed</h2>
        <ul className="mt-3 space-y-3">{issues.map((issue, index) => <li key={`${issue.kind}-${index}`} className="flex flex-wrap items-baseline justify-between gap-2 text-sm leading-relaxed">
          <span>{issue.message}</span>
          <Link to={`/ranges/${range.id}/${issue.run_id ? `activity?operation=${issue.run_id}` : 'infrastructure'}`} className="shrink-0 text-xs font-semibold text-danger underline underline-offset-4">{issue.run_id ? 'View output' : 'Inspect infrastructure'}</Link>
        </li>)}</ul>
      </section>}
      {summary.pending_requests > 0 && <ResetRequests key={range.key} rangeKey={range.key} rangeId={range.id} disabled={disabled} onSubmitted={onSubmitted} pendingOnly />}
      {summary.active_runs.map((run) => <ActiveOperation key={run.id} run={run} range={range} refresh={refresh} />)}
      <TeamsGlance range={range} summary={summary} />
    </div>
    <aside className="min-w-0 space-y-6">
      <RangeFacts range={range} summary={summary} />
      <Card className="p-5">
        <div className="mb-1 flex items-center justify-between"><h2 className="text-base font-semibold">Recent activity</h2><Link to={`/ranges/${range.id}/activity`} className="text-xs font-medium text-accent">All {range.runs.length}</Link></div>
        {range.runs.length ? range.runs.slice(0, 5).map((run) => <OperationRow key={run.id} run={run} range={range} />) : <p className="text-sm text-muted">No operations recorded.</p>}
      </Card>
    </aside>
  </div>
}

function OperationDetail({ run, range, refresh }) {
  const [events, setEvents] = useState([])
  const [eventError, setEventError] = useState(null)
  const [failure, setFailure] = useState(null)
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
    // The range payload withholds raw driver errors (they can quote a token-bearing command);
    // the run detail endpoint is the authenticated surface that carries the explanation.
    let active = true
    setFailure(run.error || null)
    if (!run.error) api.run(run.id).then((record) => { if (active) setFailure(record?.error || null) }).catch(() => { /* the event stream still carries it */ })
    return () => { active = false }
  }, [run.id, run.error])
  return <div className="space-y-5">
    <Card className="p-5 sm:p-6">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3"><div><h3 className="text-lg font-semibold">{ACTION_LABEL[run.action] || run.action}</h3><p className="mt-1 break-all font-mono text-xs text-faint">{run.id}</p></div><StatePill state={run.state} /></div>
      <StageStrip action={run.action} stage={run.stage} state={run.state} endedAt={run.ended_at} stageEvents={events.filter((event) => event.kind === 'stage')} />
      <dl className="mt-5 grid grid-cols-2 gap-4 text-xs sm:grid-cols-4">{[['Engine ref', run.engine_ref], ['Started', agoMs(run.started_at || run.created_at)], ['Duration', fmtSpan(run.started_at || run.created_at, run.ended_at)], ['Exit code', run.returncode ?? '—']].map(([label, value]) => <div key={label}><dt className="label">{label}</dt><dd className="break-words font-mono text-muted">{value || '—'}</dd></div>)}</dl>
      {failure && <div className="mt-5 rounded-xl bg-danger-soft px-4 py-2.5 text-xs leading-relaxed text-danger" role="alert"><b className="font-semibold">Failure:</b> <span className="break-words">{String(failure)}</span></div>}
      {(canPause || held || live) && <div className="mt-5 flex flex-wrap gap-2">{canPause && <Button onClick={pause}><Icon name="pause" />Pause deployment after stage</Button>}{held && <Button onClick={resume}><Icon name="play" />Resume deployment</Button>}{live && <Button variant="danger" onClick={cancel}>Cancel operation</Button>}</div>}
    </Card>
    <Card className="p-5 sm:p-6"><div className="mb-4 flex flex-wrap items-center justify-between gap-2"><h3 className="text-base font-semibold">Operation output</h3><span className="text-xs text-faint">{stream.live ? 'Event stream connected' : 'Recovering events by cursor'}</span></div><Output log={log} /></Card>
    <Card className="p-5 sm:p-6"><h3 className="mb-4 text-base font-semibold">Event timeline</h3><ErrorBanner error={eventError} /><div className="max-h-96 overflow-auto"><Timeline events={events} start={run.started_at || run.created_at} /></div></Card>
  </div>
}

function RangeActivity({ range, refresh }) {
  const [search, setSearch] = useSearchParams()
  const runs = range.runs || []
  const requested = search.get('operation')
  const selected = runs.find((run) => run.id === requested) || (!requested ? runs.find((run) => ['queued', 'running', 'pausing', 'paused'].includes(run.state)) || runs[0] : null)
  return <div>
    <h2 className="text-xl font-semibold">Activity & output</h2><p className="mb-5 mt-1 text-sm text-muted">Each operation has its own output. Selecting one does not change this range’s controls.</p>
    <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-[250px_minmax(0,1fr)]">
      <div className="max-h-[65vh] space-y-1 overflow-auto xl:sticky xl:top-6" aria-label="Select operation">{runs.map((run) => <button key={run.id} onClick={() => setSearch({ operation: run.id })} aria-pressed={selected?.id === run.id} className={`w-full rounded-xl border p-3 text-left ${selected?.id === run.id ? 'border-accent/30 bg-accent-soft' : 'border-transparent hover:bg-sunken'}`}><span className="flex flex-wrap items-center justify-between gap-2 text-sm font-semibold">{ACTION_LABEL[run.action] || run.action}<StatePill state={run.state} /></span><span className="mt-2 block break-all font-mono text-[10px] text-faint">{run.id}</span><span className="mt-1 block text-xs text-muted">{agoMs(run.created_at)}</span></button>)}</div>
      {selected ? <OperationDetail key={selected.id} run={selected} range={range} refresh={refresh} /> : <ErrorBanner error={new Error(requested ? 'This operation does not belong to this range.' : 'No operations recorded.')} />}
    </div>
  </div>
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
  if (!range) return <main className="range-container"><TopNav /><Link to="/" className="text-sm text-accent">← Active ranges</Link><div className="mt-6">{error ? <ErrorBanner error={error} onRetry={refresh} /> : <div className="flex items-center gap-3 py-12 text-sm text-muted"><Spinner />Loading range…</div>}</div></main>
  const summary = detailSummary(range)
  const origin = range.runs.find((run) => run.id === range.deploy_run_id) || range.runs[0]
  const scopedInventory = { ...range.inventory, range: { ...range.inventory?.range, ...range, inventory: undefined, runs: undefined, requests: undefined } }
  const retired = range.state === 'retired'
  const kept = range.kept_templates || []
  // A retired range records nothing but this competition's kept templates; reclaiming them
  // is the one operation left, and a full teardown is the only path that can do it.
  const reclaimable = !!range.reclaimable_templates
  // The range's own runs say whether anything currently owns the engine. `settled` is the
  // server's single answer (any non-scrim operation in flight); older payloads fall back to
  // the run list. While it is false the header's Verify/Reset, the Teams recovery actions and
  // the competition bar are all held back — a deploy is only one of the operations that move
  // the workspace under them.
  const settled = range.settled !== undefined
    ? !!range.settled
    : !summary.active_runs.some((run) => run.action !== 'scrim')
  // rangeActionBody needs the workspace's competition and the revision that built it; a
  // legacy range missing either would throw from the click handler as a toast after the
  // button already looked usable.
  const missingIdentity = !range.comp_id || !range.engine_ref
  const usable = !retired && !pending && !error && settled && !missingIdentity
  // Verify and box-reset act on DEPLOYED boxes: a deploy that never reached phase 4
  // (the golden set) has none, and each offered click produced a string of meaningless
  // check failures (2026-11-06 audit). `deploy_phase` is the range's own record; older
  // workspaces without it fall back to the failure flags.
  const deployBuilt = range.deploy_phase != null
    ? range.deploy_phase >= 4
    : !range.deploy_failed && range.state !== 'failed'
  const notBuiltReason = `This range's deploy never reached phase 4 (the golden set)${range.deploy_phase != null ? ` — it stopped at phase ${range.deploy_phase}` : ''}: there are no boxes to verify or reset. Redeploy first; destroy any leftovers the failed build recorded.`
  // A failed deploy that still holds its engine VM + bridge is the poisoned case: the
  // leftovers make every later deploy collide at preflight, so the reclaim is the one
  // action that deserves a named button, not an item behind a ⋯ menu.
  const holdingLeftovers = range.state === 'failed' && !!range.has_recorded_vms
  const canDestroy = !pending && !error && (!retired || reclaimable)
  const activeRun = summary.active_runs[0]
  // A range whose newest destroy failed is not necessarily torn down (`teardown_failed`
  // is only the state where nothing is left): the Infrastructure tab must warn either way.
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
  const validSection = SECTIONS.some(([path]) => path === section)
  if (!validSection) return <Navigate to={`/ranges/${rangeId}`} replace />
  return <main className="range-container">
    <TopNav />
    <header className="mb-6">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3"><Link to="/" className="inline-flex items-center gap-1 text-xs font-medium text-muted hover:text-accent"><Icon name="back" className="h-3 w-3" />Active ranges</Link>{range.comp_defined !== false && <Link to={`/c/${range.comp_id}`} className="text-xs text-faint hover:text-accent">Edit competition definition ↗</Link>}</div>
      <div className="flex flex-wrap items-start justify-between gap-5">
        <div className="min-w-0">
          <h1 className="display break-words text-4xl sm:text-5xl">{rangeTitle(range)}</h1>
          <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs">
            <span className={`chip px-2.5 py-1 ${range.state === 'retired' ? RANGE_CLS.retired
              : ['failed', 'teardown_failed'].includes(range.state) ? RANGE_CLS[range.state]
                : range.deploy_failed ? RANGE_CLS.failed
                  : RANGE_CLS[range.state] || 'bg-sunken text-muted'}`}>
              {range.state === 'retired' ? RANGE_LABEL.retired
                : ['failed', 'teardown_failed'].includes(range.state) ? RANGE_LABEL[range.state]
                  : range.deploy_failed ? 'Deploy failed'
                    : RANGE_LABEL[range.state] || range.state}
            </span>
            <span className="font-mono text-faint">{shortRangeId(range)}</span>
            {range.name && range.comp_id !== range.name && <span className="font-mono text-faint">{range.comp_id}</span>}
            {summary.engine_ip && <span className="font-mono text-faint" title="Recorded engine address">{summary.engine_ip}</span>}
            {activeRun && <Link to={`/ranges/${range.id}/activity?operation=${activeRun.id}`} className="font-semibold text-accent hover:underline">{ACTION_LABEL[activeRun.action] || activeRun.action} · {activeRun.state}{activeRun.stage ? ` · ${activeRun.stage}` : ''}</Link>}
          </div>
        </div>
        <div className="flex flex-wrap gap-2"><Button onClick={() => submit('verify')} disabled={!usable || !deployBuilt} title={!deployBuilt ? notBuiltReason : undefined}><Icon name="check" />Verify range</Button><Button onClick={() => setReset(true)} disabled={!usable || !deployBuilt || !range.inventory?.teams?.length} title={!deployBuilt ? notBuiltReason : undefined}><Icon name="box" />Reset a box</Button>{canDestroy && (holdingLeftovers
          ? <Button variant="danger" onClick={() => submit('destroy')} disabled={pending || !!error}><Icon name="trash" />Destroy leftover VMs</Button>
          : <ActionsMenu onDestroy={() => submit('destroy')} />)}</div>
      </div>
      <div className="mt-4"><RangeCommandBar range={range} competition={competition} onSubmitted={onSubmitted} disabled={!usable} /></div>
    </header>
    <ErrorBanner error={error} onRetry={reload} />
    {submitted && <div role="status" className="mb-5 flex flex-wrap items-center justify-between gap-2 rounded-xl bg-accent-soft px-4 py-3 text-sm"><span>Submitted <span className="font-mono text-xs">{submitted.id}</span></span><Link className="font-semibold text-accent hover:underline" to={`/ranges/${range.id}/activity?operation=${submitted.id}`}>View operation</Link></div>}
    <nav className="mb-7 flex flex-wrap gap-1 border-b border-line" aria-label="Range sections">{SECTIONS.map(([path, label, icon]) => <NavLink key={path} end to={`/ranges/${range.id}${path ? `/${path}` : ''}`} className={({ isActive }) => `inline-flex shrink-0 items-center gap-2 border-b-2 px-3 py-3 text-sm ${isActive ? 'border-accent font-semibold text-accent' : 'border-transparent text-muted hover:text-fg'}`}><Icon name={icon} />{label}{path === 'teams' && summary.pending_requests > 0 && <span className="chip bg-danger-soft text-danger">{summary.pending_requests}</span>}</NavLink>)}</nav>
    {section === '' && <RangeOverview range={range} onSubmitted={onSubmitted} refresh={reload} disabled={!usable} onDestroyLeftovers={() => submit('destroy')} />}
    {section === 'teams' && <RunTeams run={origin} inventory={scopedInventory} disabled={!usable} onSubmitted={onSubmitted} showMachines={false} />}
    {section === 'infrastructure' && <RunInfra run={origin} inventory={scopedInventory} teardownFailed={teardownIssue} />}
    {section === 'activity' && <RangeActivity range={range} refresh={reload} />}
    {section === 'evidence' && <Evidence runId={origin.id} range={range} />}
    <ResetBoxModal open={reset} onClose={() => setReset(false)} run={origin} range={range} teams={range.inventory?.teams} onSubmitted={onSubmitted} disabled={!usable || !deployBuilt} />
  </main>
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
