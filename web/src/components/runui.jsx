// Run-facing primitives shared by the Live and Runs pages and the deploy panel: state
// pills, the stage progress strip, offset-polled log views, the event list, the artifacts
// tree, and the two submit forms (new run / reset a box).
import { useEffect, useRef, useState } from 'react'
import { marked } from 'marked'
import { api, streamRunEvents } from '../api'
import { rangeActionBody } from '../rangeModel'
import { Button, ErrorBanner, Field, Modal, Spinner, inputCls } from './ui'
import { Icon, Stepper, fmtDur, fmtMem, toMs, useConfirm, useTick, useToast } from './kit'
import { LogView as LogViewImpl, prettyStage, stripEsc } from './logtex'

export { prettyStage } from './logtex'

export const ACTION_LABEL = {
  deploy: 'Deploy', plan: 'Dry run', verify: 'Verify',
  destroy: 'Destroy', scrim: 'Scrim', redeploy: 'Redeploy',
  start: 'Start', freeze: 'Freeze', resume: 'Resume', end: 'End',
  delete_team: 'Delete team',
}
export const RUN_ACTIONS = Object.keys(ACTION_LABEL)

// The eight deploy phases (create-competition.py) and the eight scrim stages
// (run-agent-scrim.py), in order.
export const DEPLOY_STAGES = ['Cleanup', 'Engine template', 'Prepare engine', 'Golden set', 'Firewall', 'Repair sweep', 'Domains/final', 'Seed']
export const SCRIM_STAGES = ['author', 'deploy', 'verify', 'blues', 'red', 'event', 'capture', 'teardown']

export const stagesFor = (action) =>
  action === 'scrim' ? SCRIM_STAGES
    : action === 'destroy' ? ['Teardown']
      : action === 'verify' ? ['Verify']
        : action === 'redeploy' ? ['Redeploy']
          : action === 'start' ? ['Competition start']
            : action === 'freeze' ? ['Competition freeze']
              : action === 'resume' ? ['Competition resume']
                : action === 'end' ? ['Competition end']
                  : action === 'delete_team' ? ['Team removal']
                    : DEPLOY_STAGES

const norm = (s) => (s || '').toLowerCase().replace(/[^a-z0-9]+/g, '')

// What the Stage column should say for a run record alone (no events). The runner stamps
// single-step actions with one stage of their own, but the store's `stage` string can carry
// the workspace's deploy phases — a 6-second Destroy then reads "phase 8/8 seed", which is
// nonsense. Single-step actions show their step only while in flight; deploy-family actions
// show the phase string prettified ("6/8 · Repair sweep").
const SINGLE_STEP = { verify: 'Verify', destroy: 'Teardown', redeploy: 'Redeploy',
                      start: 'Competition start', freeze: 'Competition freeze',
                      resume: 'Competition resume', end: 'Competition end',
                      delete_team: 'Team removal' }

export function stageLabel(run) {
  const single = SINGLE_STEP[run?.action]
  if (single) return run?.state === 'running' || run?.state === 'queued' ? single : ''
  return prettyStage(run?.stage)
}

// A card-sized progress summary from the run record alone (no stage events): where
// in its stages the run is. The board's deploy records carry "phase 4/8" as the
// stage string, so when the name match fails the fraction is parsed directly.
export function stageProgress(run) {
  const { stages, current, total, idx } = currentStep(run?.action, run?.stage, run?.state, [])
  let index = idx
  let count = total
  const fraction = typeof run?.stage === 'string' ? run.stage.match(/(\d+)\s*\/\s*(\d+)/) : null
  if (index < 0 && fraction) {
    count = Number(fraction[2]) || count
    index = Math.min(Number(fraction[1]), count || Infinity) - 1
  }
  return { total: count, idx: index, label: prettyStage(current) || SINGLE_STEP[run?.action] || '' }
}

// ── state pill ─────────────────────────────────────────────────────────────────────────────

// In-flight is the accent (with a pulse); a finished run is neutral, so a board of finished
// cards does not read as a wall of "go" colour next to the one thing still moving.
const STATE_CLS = {
  queued: 'bg-sunken text-muted',
  running: 'bg-accent-soft text-accent',
  pausing: 'bg-warn-soft text-warn',
  paused: 'bg-warn-soft text-warn',
  succeeded: 'bg-sunken text-muted',
  failed: 'bg-danger-soft text-danger',
  cancelled: 'bg-sunken text-faint',
}

export function StatePill({ state }) {
  return (
    <span className={`chip px-2.5 py-1 ${STATE_CLS[state] || 'bg-sunken text-muted'}`}>
      {state === 'running' && <span className="mr-1.5 h-1.5 w-1.5 animate-pulse rounded-full bg-accent" />}
      {state === 'paused' && <Icon name="pause" className="mr-1 h-3 w-3" />}
      {state === 'succeeded' && <Icon name="check" className="mr-1 h-3 w-3" />}
      {state}
    </span>
  )
}

// ── run failure ───────────────────────────────────────────────────────────────────────────

// The error a run died with is an operator's evidence, not a footnote. The table used to
// paint it as a 12px red caption clamped to two lines, hiding the rest behind a tooltip;
// this pulls the exception class out as a label and gives the message reading size, with
// the full text one disclosure away. Short errors stay compact and get no disclosure.
export function splitRunError(error) {
  const text = String(error ?? '').trim()
  const match = text.match(/^([A-Za-z][\w.]*(?:Error|Exception)):\s*([\s\S]*)$/)
  if (match) return { kind: match[1], body: match[2].trim() || text }
  return { kind: '', body: text }
}

export function RunError({ error, className = '' }) {
  const [expanded, setExpanded] = useState(false)
  const { kind, body } = splitRunError(error)
  const long = body.length > 120 || body.includes('\n')
  return (
    <div
      className={`overflow-hidden rounded-2xl border border-danger/25 bg-danger-soft/55 shadow-tile ${className}`}
      role="note"
      aria-label={kind ? `${kind}: run failure` : 'Run failure'}
    >
      <div className="flex items-start gap-3 px-3.5 py-3">
        <span className="mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-full bg-danger/10 text-danger ring-1 ring-inset ring-danger/20">
          <Icon name="warn" className="h-4 w-4" />
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
            {kind
              ? <span className="chip bg-danger/10 px-2 py-0.5 font-mono text-[10px] font-semibold text-danger">{kind}</span>
              : <span className="text-[10px] font-semibold uppercase tracking-[0.14em] text-danger">Run failure</span>}
          </div>
          <p className={`mt-1 whitespace-pre-wrap break-words text-[13px] leading-relaxed text-fg/90 ${expanded ? '' : 'line-clamp-2'}`}>
            {body}
          </p>
          {long && (
            <button type="button"
              onClick={(e) => { e.stopPropagation(); setExpanded((v) => !v) }}
              aria-expanded={expanded}
              className="mt-1.5 rounded-full px-2 py-0.5 text-[11px] font-semibold text-danger/85 transition hover:bg-danger/10 hover:text-danger">
              {expanded ? 'Show less' : 'Show full error'}
            </button>
          )}
        </div>
      </div>
    </div>
  )
}

// ── run actions: submit a follow-up run, teardown, cancel ──────────────────────────────────

// Inventory is authoritative; synthetic runs may carry an explicit workspace themselves.
function actionRange(run, range) {
  return {
    ...range,
    key: range?.key || run?.params?.comp_dir || run?.params?._destroy_comp_dir
      || (run?.run_dir ? `${run.run_dir.replace(/\/$/, '')}/comp` : ''),
    comp_id: range?.comp_id || run?.comp_id,
    runs: range?.runs?.length ? range.runs : run ? [run] : [],
  }
}

// Existing callers can omit range; range pages should pass the resolved inventory range.
export function useRunActions(run, onChanged, range) {
  const toast = useToast()
  const ask = useConfirm()
  const busy = useRef(false)
  const submit = async (body) => {
    // A double-click submitted two verifies (or two redeploys) before the first response
    // landed; the second click is the same click.
    if (busy.current) return undefined
    busy.current = true
    try {
      const created = await api.submitRun({
        ...body,
        ...rangeActionBody(actionRange(run, range), body.action, body.params),
      })
      toast(`${ACTION_LABEL[body.action] || body.action} submitted · ${created.id}`)
      onChanged?.(created)
      return created
    } catch (e) { toast(e.message, 'error') }
    finally { busy.current = false }
  }
  const destroy = async () => {
    const ok = await ask({
      title: `Teardown ${range?.comp_id || run?.comp_id}?`, danger: true, confirm: 'Destroy',
      body: range?.reclaimable_templates
        ? <>This range is retired; a full teardown reclaims the kept templates it still records. Everything else it created is already gone.</>
        : range?.deploying
          ? <>Runs <span className="font-mono">destroy-competition.py</span> against this range's explicit workspace. The deploy still building it is cancelled first; the VMs it created are removed.</>
          : <>Runs <span className="font-mono">destroy-competition.py</span> against this range's explicit workspace — the VMs it created are removed.</>,
    })
    if (ok) return submit({ action: 'destroy' })
  }
  const cancel = async () => {
    const ok = await ask({
      title: 'Cancel this run?', danger: true, confirm: 'Cancel run', dismiss: 'Keep running',
      body: "Kills the run's process group. The range may be left half-built.",
    })
    if (!ok) return
    try { await api.cancelRun(run.id); toast('Cancel requested'); onChanged() } catch (e) { toast(e.message, 'error') }
  }
  const pause = async () => {
    try {
      const r = await api.pauseRun(run.id)
      toast(r?.detail || 'Pause requested')
      onChanged()
    } catch (e) { toast(e.message, 'error') }
  }
  const resume = async () => {
    try { await api.resumeRun(run.id); toast('Resume requested'); onChanged() } catch (e) { toast(e.message, 'error') }
  }
  // A held run's process is alive, so Cancel stays offered; only a moving deploy can be asked
  // to hold at a boundary.
  const live = !!run && ['running', 'queued', 'pausing', 'paused'].includes(run.state)
  const held = !!run && (run.state === 'pausing' || run.state === 'paused')
  const canPause = !!run && run.action === 'deploy' && (run.state === 'running' || run.state === 'queued')
  return { submit, destroy, cancel, pause, resume, live, held, canPause }
}

// ── stage progress strip ───────────────────────────────────────────────────────────────────

// Seconds spent per step: consecutive stage events bound each step, and the last runs to the
// run's end (or now). Keyed by index when the event carries one, else by normalized name —
// records written before the runner stamped index/total only have the name.
function stageDurations(stageEvents, endedAt) {
  const out = {}
  stageEvents.forEach((ev, i) => {
    const start = toMs(ev.ts)
    if (!start) return
    const next = stageEvents[i + 1]
    const end = next ? toMs(next.ts) : (endedAt ? toMs(endedAt) : Date.now())
    const d = (end - start) / 1000
    if (Number.isFinite(ev.index)) out[ev.index - 1] = d
    if (ev.stage) out[norm(ev.stage)] = d
  })
  return out
}

// Which step the run is on. The index the runner stamps on the stage event is authoritative;
// matching stage names is the fallback for older records. A started single-step action is in
// its one step by definition — without that a failed teardown drew an all-grey "no progress"
// bar, because a destroy's stage string never matched "Teardown" (2026-10-14).
function currentStep(action, stage, state, stageEvents) {
  const stages = stagesFor(action)
  // The events are the wire truth: the runner stamps one per phase transition, while the
  // record's `stage` string only moves when the store write lands. The chip sat at
  // "1/8 · Cleanup" for twelve minutes beside a log in phases 2-3 because the record won
  // (2026-11-06 audit). With events present they decide `current` — but only events the
  // step list can place (an indexed or name-matching one); an unplaceable note must not
  // reset a chip the record already knows how to draw.
  const placeable = [...stageEvents].reverse().find((e) => Number.isFinite(e.index)
    || (e.stage && stages.some((s) => norm(s) === norm(e.stage)
      || norm(e.stage).includes(norm(s)) || norm(s).includes(norm(e.stage)))))
  const current = placeable?.stage || stage || ''
  const indexed = [...stageEvents].reverse().find((e) => Number.isFinite(e.index))
  const total = stages.length || indexed?.total || 0
  let idx = -1
  if (indexed) idx = Math.min(indexed.index, total) - 1
  else if (current) {
    idx = stages.findIndex((s) => norm(s) === norm(current))
    if (idx < 0) idx = stages.findIndex((s) => norm(current).includes(norm(s)) || norm(s).includes(norm(current)))
  }
  if (idx < 0 && total === 1 && state !== 'queued' && (indexed || current)) idx = 0
  return { stages, current, total, idx }
}

export function StageStrip({ action, stage, state, endedAt, stageEvents = [] }) {
  // Only a live run's elapsed moves; a finished strip is static, so a board of finished cards
  // must not re-render every second.
  useTick(state === 'running' || state === 'queued' ? 1000 : 60000)
  const [open, setOpen] = useState(false)
  const { stages, current, total, idx } = currentStep(action, stage, state, stageEvents)
  const durs = stageDurations(stageEvents, endedAt)
  const succeeded = state === 'succeeded'
  const failed = state === 'failed' || state === 'cancelled'
  // The runner records the last COMPLETED step, so a failure is the one after it (or the
  // first step when nothing completed).
  const failIdx = failed && total ? Math.min(idx + 1, total - 1) : -1
  const startMs = toMs(stageEvents[0]?.ts)
  const elapsed = startMs ? ((endedAt ? toMs(endedAt) : Date.now()) - startMs) / 1000 : null
  const dur = (i, s) => durs[i] ?? durs[norm(s)]
  const stepState = (i) => {
    if (failed) return i === failIdx ? 'fail' : i <= idx ? 'done' : 'todo'
    if (succeeded) return 'done'
    return i === idx ? 'cur' : idx >= 0 && i < idx ? 'done' : 'todo'
  }

  // A finished run collapses to its summary bar: the steps are history, and every finished
  // card on a board then has the same height.
  if ((succeeded || failed) && !open) {
    const label = failed
      ? `failed at ${stages[failIdx] || prettyStage(current) || 'the last step'}`
      : 'complete'
    return (
      <button onClick={() => setOpen(true)} className="group w-full text-left" title="Show the steps">
        <div className={`h-2.5 rounded-full ${failed ? 'bg-danger' : 'bg-accent'}`} />
        <div className="mt-1.5 flex items-center gap-2 text-[11px]">
          <span className={`font-semibold tabular-nums ${failed ? 'text-danger' : 'text-muted'}`}>
            {succeeded ? total : Math.max(idx + 1, 0)}/{total}
          </span>
          <span className={`min-w-0 truncate ${failed ? 'text-danger' : 'text-muted'}`}>{label}</span>
          {elapsed != null && <span className="shrink-0 tabular-nums text-faint">{fmtDur(elapsed)}</span>}
          <Icon name="chevron" className="ml-auto h-3.5 w-3.5 shrink-0 rotate-90 text-faint transition group-hover:text-fg" />
        </div>
      </button>
    )
  }

  return (
    <div>
      {/* Eight stages don't fit one row of a half-width card — wrap to a 2x4 grid. */}
      <div className={stages.length > 4 ? 'grid grid-cols-4 gap-x-1 gap-y-2' : 'flex items-stretch gap-1'}>
        {stages.map((s, i) => {
          const st = stepState(i)
          const d = dur(i, s)
          return (
            <div key={s} className="min-w-0 flex-1" title={`${s}${d != null ? ` · ${fmtDur(d)}` : ''}`}>
              <div className={`h-2.5 rounded-full transition-colors ${
                st === 'fail' ? 'bg-danger'
                  : st === 'cur' ? 'animate-pulse bg-accent'
                    : st === 'done' ? 'bg-accent' : 'bg-line'}`} />
              <div className={`mt-1 truncate text-[9px] font-semibold uppercase tracking-wider ${
                st === 'fail' ? 'text-danger' : st === 'cur' ? 'text-accent' : st === 'done' ? 'text-muted' : 'text-faint'}`}>{s}</div>
              <div className="truncate text-[9px] tabular-nums text-faint">{d != null ? fmtDur(d) : ''}</div>
            </div>
          )
        })}
      </div>
      <div className="mt-2 flex items-center gap-2 text-xs text-muted">
        <span className={`h-2 w-2 shrink-0 rounded-full ${failed ? 'bg-danger' : succeeded ? 'bg-accent' : 'animate-pulse bg-accent'}`} />
        <span className="min-w-0 truncate">
          {failed ? `failed at ${stages[failIdx] || prettyStage(current) || 'the last step'}`
            : succeeded ? `${total} step${total === 1 ? '' : 's'} complete`
              : prettyStage(current) || 'waiting for the first stage'}
        </span>
        {elapsed != null && <span className="ml-auto shrink-0 tabular-nums text-faint">{fmtDur(elapsed)}</span>}
        {(succeeded || failed) && (
          <button onClick={() => setOpen(false)} className="shrink-0 rounded-full p-0.5 text-faint hover:text-fg"
            title="Collapse the steps" aria-label="Collapse the steps">
            <Icon name="chevron" className="h-3.5 w-3.5 -rotate-90" />
          </button>
        )}
      </div>
    </div>
  )
}

// Vertical stage stepper + folded lifecycle milestones + compact run metadata for the
// Range Activity left rail. Replaces the duplicated horizontal StageStrip + Event timeline.
export function StageRail({ run, events = [], phaseLines = {}, onJumpPhase }) {
  useTick(run?.state === 'running' || run?.state === 'queued' ? 1000 : 60000)
  const stageEvents = events.filter((e) => e.kind === 'stage')
  const { stages, total, idx } = currentStep(run?.action, run?.stage, run?.state, stageEvents)
  const multi = stages.length > 1
  const durs = stageDurations(stageEvents, run?.ended_at)
  const succeeded = run?.state === 'succeeded'
  const failed = run?.state === 'failed' || run?.state === 'cancelled'
  const failIdx = failed && total ? Math.min(idx + 1, total - 1) : -1
  const startTs = run?.started_at || run?.created_at
  const stepState = (i) => {
    if (failed) return i === failIdx ? 'fail' : i <= idx ? 'done' : 'todo'
    if (succeeded) return 'done'
    return i === idx ? 'cur' : idx >= 0 && i < idx ? 'done' : 'todo'
  }
  const dur = (i, s) => durs[i] ?? durs[norm(s)]
  const fmtOffset = (ts) => {
    const a = toMs(startTs), b = toMs(ts)
    return a && b && b >= a ? `+${fmtDur((b - a) / 1000)}` : ''
  }
  // On multi-stage ops, filter out redundant queued/running lifecycle pings and keep only
  // notable operator/system milestones (pause, resume, cancel, auto-reclaim, orphan, etc.).
  const milestones = events.filter((ev) => {
    if (ev.kind === 'stage') return false
    if (!multi) return true
    const st = ev.data?.state || ev.state || ''
    return !['queued', 'running', 'succeeded'].includes(st) || !!ev.stage || !!ev.data?.resumed || !!ev.data?.auto_reclaim_run
  })
  const milestoneLabel = (ev) => {
    if (ev.stage) return ev.stage
    if (ev.data?.resumed) return 'Resumed'
    if (ev.data?.auto_reclaim_run) return `Auto-reclaim (${ev.data.auto_reclaim_run})`
    const st = ev.data?.state || ev.state || ev.kind
    return st ? st.charAt(0).toUpperCase() + st.slice(1).replace(/_/g, ' ') : ev.kind
  }

  return (
    <div className="panel divide-y divide-line overflow-hidden xl:sticky xl:top-6">
      {multi ? (
        <div className="p-3.5">
          <div className="mb-2.5 flex items-center justify-between gap-2">
            <span className="label !mb-0">Pipeline</span>
            <span className="font-mono text-[11px] tabular-nums text-faint">
              {succeeded ? total : Math.max(idx + 1, 0)}/{total}
            </span>
          </div>
          <ol className="space-y-1">
            {stages.map((s, i) => {
              const st = stepState(i)
              const d = dur(i, s)
              const line = phaseLines[i + 1]
              const clickable = !!(line && onJumpPhase)
              return (
                <li key={s}>
                  <button type="button" disabled={!clickable}
                    onClick={() => clickable && onJumpPhase(line)}
                    title={clickable ? `Jump log to ${i + 1}/${total} ${s}` : s}
                    className={`flex w-full items-center gap-2.5 rounded-lg px-2 py-1.5 text-left text-xs transition ${
                      st === 'cur' ? 'bg-accent-soft font-semibold text-accent'
                        : st === 'fail' ? 'bg-danger-soft font-semibold text-danger'
                          : clickable ? 'text-fg hover:bg-sunken' : 'text-faint'
                    } ${clickable ? 'cursor-pointer' : 'cursor-default'}`}>
                    <span className={`h-2 w-2 shrink-0 rounded-full ${
                      st === 'fail' ? 'bg-danger'
                        : st === 'cur' ? 'animate-pulse bg-accent'
                          : st === 'done' ? 'bg-accent' : 'border border-edge bg-transparent'
                    }`} />
                    <span className="w-3.5 shrink-0 font-mono text-[10px] tabular-nums text-faint">{i + 1}</span>
                    <span className="min-w-0 flex-1 truncate">{s}</span>
                    {d != null && <span className="shrink-0 font-mono text-[10px] tabular-nums text-faint">{fmtDur(d)}</span>}
                  </button>
                </li>
              )
            })}
          </ol>
        </div>
      ) : (
        <div className="p-3.5">
          <span className="label !mb-2.5 block">Timeline</span>
          {milestones.length ? (
            <ol className="relative space-y-2.5 border-l border-line pl-3.5">
              {milestones.map((ev) => (
                <li key={ev.seq} className="relative text-xs">
                  <span className="absolute -left-[18px] top-1.5 h-1.5 w-1.5 rounded-full bg-accent" />
                  <div className="flex items-baseline justify-between gap-2">
                    <span className="min-w-0 truncate font-medium text-fg">{milestoneLabel(ev)}</span>
                    <span className="shrink-0 font-mono text-[10px] tabular-nums text-faint">{fmtOffset(ev.ts)}</span>
                  </div>
                  {ev.ts && <div className="font-mono text-[10px] text-faint">{new Date(toMs(ev.ts)).toLocaleTimeString()}</div>}
                </li>
              ))}
            </ol>
          ) : (
            <p className="text-xs text-faint">Waiting for events…</p>
          )}
        </div>
      )}

      {multi && milestones.length > 0 && (
        <div className="p-3.5">
          <span className="label !mb-2 block">Milestones</span>
          <ul className="space-y-1.5">
            {milestones.map((ev) => (
              <li key={ev.seq} className="flex items-baseline justify-between gap-2 text-xs">
                <span className="min-w-0 truncate text-muted" title={milestoneLabel(ev)}>{milestoneLabel(ev)}</span>
                <span className="shrink-0 font-mono text-[10px] tabular-nums text-faint">{fmtOffset(ev.ts)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <dl className="grid grid-cols-2 gap-x-3 gap-y-2.5 bg-sunken/35 p-3.5 text-xs">
        <div>
          <dt className="label !mb-0.5">Engine ref</dt>
          <dd className="truncate font-mono text-muted" title={run?.engine_ref}>{run?.engine_ref || '—'}</dd>
        </div>
        <div>
          <dt className="label !mb-0.5">Exit code</dt>
          <dd className="font-mono tabular-nums text-muted">{run?.returncode ?? '—'}</dd>
        </div>
        <div>
          <dt className="label !mb-0.5">Duration</dt>
          <dd className="font-mono tabular-nums text-muted">
            {startTs ? fmtDur(((run?.ended_at ? toMs(run.ended_at) : Date.now()) - toMs(startTs)) / 1000) : '—'}
          </dd>
        </div>
        <div>
          <dt className="label !mb-0.5">Run ID</dt>
          <dd className="truncate font-mono text-[11px] text-faint" title={run?.id}>{run?.id || '—'}</dd>
        </div>
      </dl>
    </div>
  )
}

// ── log: offset polling of /runs/{id}/log ─────────────────────────────────────────────────

export function useRunLog(runId) {
  const [log, setLog] = useState({ text: '', running: true, returncode: null })
  useEffect(() => {
    setLog({ text: '', running: !!runId, returncode: null })
    if (!runId) return
    let stop = false, timer, offset = 0
    const tick = async () => {
      try {
        const r = await api.runLog(runId, offset)
        if (stop) return
        offset = r.offset
        setLog((l) => ({ text: l.text + (r.text || ''), running: !!r.running, returncode: r.returncode }))
        if (!r.running && !r.text) return
      } catch { /* server restarted; keep polling */ }
      if (!stop) timer = setTimeout(tick, 1500)
    }
    tick()
    return () => { stop = true; clearTimeout(timer) }
  }, [runId])
  return log
}

// The shared log view lives in logtex.jsx (ANSI parsing, repeat folding, search, exact phase
// jumps); the drawer and the run page's Output panel both render through it. `focus` is an
// optional jump target from the diagnosis panel: {line} (1-based), identity-re-triggered.
export function LogView({ log, height = '60vh', showPhases = false, focus = null }) {
  return <LogViewImpl log={log} height={height} showPhases={showPhases} focus={focus} />
}

export function RunLogModal({ open, onClose, title, log }) {
  return (
    <Modal wide open={open} onClose={onClose} title={title || 'Run log'}>
      {log && <LogView log={log} />}
    </Modal>
  )
}

// Small always-following tail for run cards.
export function LogTail({ text, height = '8rem' }) {
  const pre = useRef()
  useEffect(() => { if (pre.current) pre.current.scrollTop = pre.current.scrollHeight }, [text])
  return <pre ref={pre} style={{ height }} className="overflow-auto overscroll-contain rounded-xl border border-line bg-sunken/70 p-3 font-mono text-[11px] leading-relaxed text-fg">{stripEsc(text) || ' '}</pre>
}

// ── live events: SSE with an offset-polling fallback ───────────────────────────────────────

export function useRunEvents(runId, onEvent, enabled = true) {
  const [updated, setUpdated] = useState(null) // ms timestamp of the last event or keepalive
  const [live, setLive] = useState(false) // an SSE stream is currently open
  const cb = useRef(onEvent)
  cb.current = onEvent
  useEffect(() => {
    setUpdated(null); setLive(false)
    if (!runId || !enabled) return
    let stop = false, ctrl, timer, wake, polling
    // SSE is live-only: its `since` parameter is not a durable replay cursor. Keep the
    // cursor advanced ONLY by /events responses, even when a newer SSE event arrives.
    let cursor = 0
    const seen = new Set()
    const take = (ev) => {
      if (stop || !ev) return
      if (ev.seq != null) {
        const seq = Number(ev.seq)
        if (seen.has(seq)) return
        seen.add(seq)
      }
      setUpdated(Date.now())
      cb.current?.(ev)
    }
    const poll = () => {
      if (stop) return Promise.resolve()
      if (polling) return polling
      polling = (async () => {
        try {
          const r = await api.runEvents(runId, cursor)
          if (stop) return
          r.events?.forEach(take)
          cursor = Math.max(cursor, Number(r.next) || 0)
          setUpdated(Date.now())
        } catch { /* transient; retain the durable cursor for the next recovery */ }
      })().finally(() => { polling = null })
      return polling
    }
    const loop = async () => {
      while (!stop) {
        ctrl = new AbortController()
        try {
          // Open before recovering, and keep polling while connected to cover the
          // subscribe/replay race and a silently lost push. take() deduplicates both.
          const stream = streamRunEvents(runId, (ev) => {
            if (!stop) setLive(true)
            take(ev)
          }, {
            since: cursor, signal: ctrl.signal,
            onKeepalive: () => { if (!stop) { setLive(true); setUpdated(Date.now()) } },
          })
          void poll()
          await stream
        } catch { /* stream refused or dropped; recover from the durable endpoint */ }
        if (stop) return
        setLive(false)
        await poll()
        if (stop) return
        await new Promise((resolve) => { wake = resolve; timer = setTimeout(resolve, 3000) })
      }
    }
    const recovery = setInterval(poll, 5000)
    void loop()
    return () => {
      stop = true
      ctrl?.abort()
      clearInterval(recovery); clearTimeout(timer); wake?.()
    }
  }, [runId, enabled])
  return { updated, live }
}

// ── events + artifacts ─────────────────────────────────────────────────────────────────────

// Current events flatten payload fields at the top level; accept old nested records too.
export function eventText(ev) {
  const data = ev?.data
  const fields = { ...(data && typeof data === 'object' ? data : {}), ...ev }
  const text = fields.error || fields.message || fields.text
    || (Array.isArray(fields.cmd) ? fields.cmd.join(' ') : fields.cmd)
    || (typeof data === 'string' ? data : '')
  if (text) return typeof text === 'string' ? text : JSON.stringify(text)
  return [
    fields.state,
    fields.returncode != null ? `rc ${fields.returncode}` : '',
    fields.request != null ? `request ${fields.request}` : '',
    fields.team ? `team ${fields.team}` : '',
    fields.box ? `box ${fields.box}` : '',
    fields.resumed ? 'resumed' : '',
  ].filter(Boolean).join(' · ')
}

export function EventList({ events }) {
  if (!events?.length) return <p className="text-xs text-faint">No events yet.</p>
  return (
    <ul className="space-y-1.5">
      {events.map((ev) => (
        <li key={ev.seq} className="flex items-baseline gap-2 text-xs">
          <span className="shrink-0 font-mono text-[10px] tabular-nums text-faint">{ev.ts ? new Date(toMs(ev.ts)).toLocaleTimeString() : ''}</span>
          <span className={`chip shrink-0 px-1.5 py-0 ${ev.kind === 'stage' ? 'bg-accent-soft text-accent' : 'bg-sunken text-faint'}`}>{ev.kind}</span>
          <span className="min-w-0 truncate text-muted">
            {ev.stage && <b className="font-semibold text-fg">{ev.stage} </b>}
            {eventText(ev)}
          </span>
        </li>
      ))}
    </ul>
  )
}

// The artifacts endpoint returns an evidence tree; accept the plausible shapes and
// flatten to rows. Leaf fields beyond path/size are surfaced as a title tooltip.
function flattenArtifacts(node, prefix = '', out = []) {
  if (!node) return out
  if (Array.isArray(node)) { node.forEach((n) => flattenArtifacts(n, prefix, out)); return out }
  if (typeof node === 'string') { out.push({ path: prefix ? `${prefix}/${node}` : node }); return out }
  const name = node.path || node.name || ''
  const full = prefix && name ? `${prefix}/${name}` : name
  const kids = node.children || node.files || node.items
  if (kids) flattenArtifacts(kids, full, out)
  else if (full) out.push({ ...node, path: full })
  return out
}

export function ArtifactsList({ runId }) {
  const [rows, setRows] = useState(null)
  const [err, setErr] = useState(null)
  const [preview, setPreview] = useState(null) // {path, name}
  useEffect(() => {
    // Switching runs while a slow artifact fetch is in flight used to paint the previous
    // run's list under the new run's header.
    let active = true
    setRows(null); setErr(null)
    api.runArtifacts(runId)
      .then((d) => { if (active) setRows(flattenArtifacts(d?.artifacts ?? d?.files ?? d?.items ?? d?.tree ?? d?.children ?? d)) })
      .catch((e) => { if (active) setErr(e) })
    return () => { active = false }
  }, [runId])
  if (err) return <ErrorBanner error={err} />
  if (!rows) return <Spinner />
  if (!rows.length) return <p className="text-xs text-faint">No artifacts collected yet.</p>
  // The API needs the bearer header, so a plain href cannot do it. A row click opens the
  // file in-app; the trailing icon downloads it without leaving the page.
  const grab = async (path) => {
    try {
      const blob = await api.runArtifactFile(runId, path)
      const a = document.createElement('a')
      a.href = URL.createObjectURL(blob)
      a.download = path.split('/').pop()
      a.click()
      URL.revokeObjectURL(a.href)
    } catch (e) { setErr(e) }
  }
  return (
    <>
      <ul className="space-y-1.5">
        {rows.map((r) => (
          <li key={r.path} className="group flex items-center gap-1">
            <button onClick={() => setPreview({ path: r.path })} title={`Preview ${r.path}`}
              className="flex min-w-0 flex-1 items-center gap-2 rounded-xl px-2 py-0.5 text-left text-xs transition hover:bg-sunken">
              <Icon name="packet" className="h-3.5 w-3.5 shrink-0 text-faint" />
              <span className="min-w-0 truncate font-mono text-muted">{r.path}</span>
              {(r.bytes ?? r.size) != null && <span className="shrink-0 tabular-nums text-faint">{r.bytes ?? r.size}</span>}
            </button>
            <button onClick={() => grab(r.path)} title={`Download ${r.path}`} aria-label={`Download ${r.path}`}
              className="shrink-0 rounded-lg px-2 py-1 text-[11px] text-muted transition hover:bg-sunken hover:text-accent focus-visible:outline focus-visible:outline-accent">
              Download
            </button>
          </li>
        ))}
      </ul>
      <ArtifactPreview runId={runId} file={preview} onClose={() => setPreview(null)} onDownload={(p) => grab(p)} />
    </>
  )
}

// An artifact/evidence file opened in-app. Markdown renders, JSON pretty-prints, everything
// else shows as text — a 200-file evidence tree is useless if the report itself can't be
// read. Oversized files fall back to download; binary types go straight to download.
const TEXTY = /\.(md|json|jsonl|txt|log|env|py|ya?ml|conf|ini|toml)$/i

export function ArtifactPreview({ runId, file, onClose, onDownload }) {
  const [state, setState] = useState(null) // {kind: 'md'|'json'|'text', text} | {kind: 'binary'}
  const [err, setErr] = useState(null)
  const name = file?.path?.split('/').pop() || ''
  useEffect(() => {
    // Same selection race as the list: a slow file must not render over the one picked next.
    let active = true
    setState(null); setErr(null)
    if (!file) return () => { active = false }
    ;(async () => {
      try {
        const blob = await api.runArtifactFile(runId, file.path)
        if (!active) return
        const pretty = file.path.endsWith('.json') || file.path.endsWith('.jsonc')
        if (!TEXTY.test(file.path) && !blob.type.startsWith('text/')) { setState({ kind: 'binary' }); return }
        const text = await blob.text()
        if (!active) return
        if (text.length > 2_000_000) { setState({ kind: 'binary' }); return } // preview limit; download still works
        setState({ kind: pretty ? 'json' : file.path.endsWith('.md') ? 'md' : 'text', text })
      } catch (e) { if (active) setErr(e) }
    })()
    return () => { active = false }
  }, [file, runId]) // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <Modal wide open={!!file} onClose={onClose} title={name}>
      <ErrorBanner error={err} />
      {!file ? null : !state ? <div className="flex justify-center p-8"><Spinner /></div> : (
        <>
          {state.kind === 'md' && (
            <div className="prose prose-sm max-h-[60vh] max-w-none overflow-auto rounded-xl border border-line bg-sunken/50 p-5 text-fg dark:prose-invert prose-headings:font-[family-name:var(--font-display)] prose-headings:font-semibold prose-a:text-accent"
              dangerouslySetInnerHTML={{ __html: marked.parse(state.text) }} />
          )}
          {state.kind === 'json' && (
            <pre className="max-h-[60vh] overflow-auto rounded-xl border border-line bg-sunken/60 p-4 font-mono text-xs leading-relaxed text-fg">
              {(() => { try { return JSON.stringify(JSON.parse(state.text), null, 2) } catch { return state.text } })()}
            </pre>
          )}
          {state.kind === 'text' && (
            <pre className="max-h-[60vh] overflow-auto rounded-xl border border-line bg-sunken/60 p-4 font-mono text-xs leading-relaxed text-fg">{state.text}</pre>
          )}
          {state.kind === 'binary' && (
            <p className="text-sm text-muted">This file is too large or not text to preview here{onDownload && <> — use the download button below</>}.</p>
          )}
          <div className="mt-4 flex items-center justify-between gap-3">
            <span className="truncate font-mono text-[11px] text-faint" title={file.path}>{file.path}</span>
            {onDownload && <Button onClick={() => onDownload(file.path)}><Icon name="packet" />Download</Button>}
          </div>
        </>
      )}
    </Modal>
  )
}

// ── submit forms ───────────────────────────────────────────────────────────────────────────

// "Deploy range": the competition page's deploy panel condensed into a modal — placement,
// start-after-deploy and a footprint, so the board's primary action is never a lesser form.
export function NewRunModal({ open, onClose, comps, initial = {}, onSubmitted, allowedActions = RUN_ACTIONS }) {
  if (allowedActions.length === 1 && allowedActions[0] === 'deploy')
    return <DeployRangeModal open={open} onClose={onClose} comps={comps} initial={initial} onSubmitted={onSubmitted} />
  return <GenericRunModal open={open} onClose={onClose} comps={comps} initial={initial} onSubmitted={onSubmitted} allowedActions={allowedActions} />
}

function DeployRangeModal({ open, onClose, comps, initial = {}, onSubmitted }) {
  const [form, setForm] = useState({ comp_id: '', engine_ref: '', teams: 2, scoring_vmid: '', start_after_deploy: false, engine_node: '', team_node: '', nodes: [], platform: 'proxmox' })
  const [catalog, setCatalog] = useState([])
  const [detail, setDetail] = useState(null)
  const [activeRuns, setActiveRuns] = useState([])
  const [err, setErr] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const busy = useRef(false)
  useEffect(() => {
    if (!open) return
    setForm({ comp_id: '', engine_ref: '', teams: 2, scoring_vmid: '', start_after_deploy: false,
      engine_node: '', team_node: '', nodes: [], platform: 'proxmox', ...initial, action: undefined })
    setErr(null); setDetail(null); setSubmitting(false); busy.current = false
    api.nodes().then((c) => {
      const all = c.nodes || []
      const prox = all.filter((n) => (n.platform || 'proxmox') === 'proxmox')
      const gcp = all.find((n) => n.platform === 'gcp')
      setCatalog(all)
      setForm((f) => ({ ...f, nodes: prox.map((n) => n.name),
                        platform: prox.length || !gcp ? 'proxmox' : 'gcp' }))
    }).catch(() => {})
  }, [open]) // eslint-disable-line react-hooks/exhaustive-deps
  // The chosen competition's own definition drives the footprint and the no-boxes guard;
  // a summary entry only carries counts, so pull the detail once per selection.
  useEffect(() => {
    if (!open || !form.comp_id) { setDetail(null); return }
    let active = true
    api.comp(form.comp_id).then((c) => { if (active) setDetail(c) }).catch(() => { if (active) setDetail(null) })
    return () => { active = false }
  }, [open, form.comp_id])
  useEffect(() => {
    if (!open || !form.comp_id) { setActiveRuns([]); return undefined }
    // The competition page's panel warns about a concurrent deploy; this modal (the Live and
    // run pages' entry point) used to submit a second one silently.
    let active = true
    const load = () => api.runs().then((rows) => {
      if (!active) return
      setActiveRuns((rows || []).filter((r) => r.comp_id === form.comp_id
        && ['queued', 'running', 'pausing', 'paused'].includes(r.state)))
    }).catch(() => {})
    load()
    const timer = setInterval(load, 15000)
    return () => { active = false; clearInterval(timer) }
  }, [open, form.comp_id])
  const teams = Number(form.teams) || 0
  const boxes = detail?.boxes || []
  const sum = (key) => boxes.reduce((total, box) => total + (Number(box[key]) || 0), 0)
  // The catalog carries both backends; a gcp run takes no node list (its zone is the
  // catalog's gcp target), so only proxmox hosts appear as placement choices.
  const proxmoxNodes = catalog.filter((n) => (n.platform || 'proxmox') === 'proxmox')
  const gcpTarget = catalog.find((n) => n.platform === 'gcp')
  const isGcp = form.platform === 'gcp'
  const selected = proxmoxNodes.filter((n) => form.nodes.includes(n.name))
  const toggleNode = (name) => setForm((f) => ({
    ...f, nodes: f.nodes.includes(name) ? f.nodes.filter((x) => x !== name) : [...f.nodes, name],
    engine_node: f.engine_node === name && !f.nodes.includes(name) ? '' : f.engine_node,
  }))
  const submit = async (e) => {
    e.preventDefault()
    // A double-click submitted two deploys before the first response closed the dialog.
    if (busy.current) return
    busy.current = true; setSubmitting(true)
    try {
      const run = await api.submitRun({
        comp_id: form.comp_id, action: 'deploy', engine_ref: form.engine_ref, teams,
        // A gcp run takes no node list and no Proxmox VMID: its zone is the catalog entry.
        platform: form.platform,
        scoring_vmid: isGcp || !form.scoring_vmid ? null : Number(form.scoring_vmid),
        engine_node: isGcp ? '' : form.engine_node,
        team_node: isGcp ? '' : form.team_node, nodes: isGcp ? [] : form.nodes,
        // deploy and start are separate steps; the checkbox buys the one-shot back
        ...(form.start_after_deploy ? { params: { start_after_deploy: true } } : {}),
      })
      onSubmitted?.(run)
      onClose()
    } catch (e2) { setErr(e2) }
    finally { busy.current = false; setSubmitting(false) }
  }
  return (
    <Modal wide open={open} onClose={onClose} title="Deploy range">
      <form onSubmit={submit} className="space-y-4">
        <ErrorBanner error={err} />
        {!!activeRuns.length && (
          <div className="rounded-2xl bg-accent-soft px-4 py-2.5 text-xs text-accent">
            <span className="font-semibold">{ACTION_LABEL[activeRuns[0].action] || activeRuns[0].action}</span>{' '}
            ({activeRuns[0].id}) is still in flight for this competition — a second concurrent
            deploy may collide on the engine.
          </div>
        )}
        <div className="grid gap-5 sm:grid-cols-2">
          <div className="space-y-4">
            <Field label="Competition">
              <select className={inputCls} value={form.comp_id} required autoFocus
                onChange={(e) => setForm({ ...form, comp_id: e.target.value })}>
                <option value="" disabled>Choose a competition…</option>
                {(comps || []).map((c) => <option key={c.id} value={c.id}>{c.name} ({c.id})</option>)}
              </select>
            </Field>
            {detail && <p className="-mt-2 text-xs text-muted">{boxes.length} boxes per team — {boxes.map((b) => b.name).join(', ')}</p>}
            <Field label="Teams"><Stepper value={form.teams} onChange={(v) => setForm({ ...form, teams: v })} /></Field>
            <label className="flex items-start gap-3 rounded-lg border border-line bg-sunken/50 px-3 py-2.5 text-sm">
              <input type="checkbox" className="mt-0.5 accent-[var(--accent)]" checked={form.start_after_deploy}
                onChange={(e) => setForm({ ...form, start_after_deploy: e.target.checked })} />
              <span>Start scoring right after the deploy
                <span className="block text-xs text-faint">Off (default) leaves the clock unstarted — start it from the range page when ready.</span>
              </span>
            </label>
            {detail && (
              <div className="grid grid-cols-3 gap-2 rounded-xl border border-line bg-sunken/50 p-3 text-center">
                <div title={`${teams} × ${boxes.length} boxes, + engine`}><div className="text-lg font-semibold tabular-nums">{teams * boxes.length}</div><div className="text-[10px] font-semibold uppercase tracking-wider text-faint">VMs</div></div>
                <div title="Team boxes only"><div className="text-lg font-semibold tabular-nums">{fmtMem(teams * sum('memory_mb'))}</div><div className="text-[10px] font-semibold uppercase tracking-wider text-faint">RAM</div></div>
                <div><div className="text-lg font-semibold tabular-nums">{teams * sum('cpu')}</div><div className="text-[10px] font-semibold uppercase tracking-wider text-faint">vCPU</div></div>
              </div>
            )}
            <details className="rounded-xl border border-line px-3 py-2 text-sm">
              <summary className="cursor-pointer text-xs font-semibold text-muted hover:text-accent">Advanced options</summary>
              <div className="mt-3 space-y-4">
                <Field label="Engine ref" hint="Branch, SHA or tag. Leave empty to use the service's own pin — main, the integration branch.">
                  <input className={`${inputCls} font-mono`} value={form.engine_ref} placeholder="main"
                    onChange={(e) => setForm({ ...form, engine_ref: e.target.value })} />
                </Field>
                {!isGcp && <>
                  <Field label="Engine VM ID" hint="Free Proxmox VMID; preflight refuses collisions.">
                    <input inputMode="numeric" className={`${inputCls} font-mono`} value={form.scoring_vmid} placeholder="auto"
                      onChange={(e) => setForm({ ...form, scoring_vmid: e.target.value.replace(/\D/g, '') })} />
                  </Field>
                  <Field label="Team pin" hint="Pin one team to one node as number=node, e.g. 130=node-a. Teams without a pin fill the selected nodes in order.">
                    <input className={`${inputCls} font-mono`} placeholder="e.g. 130=node-a" value={form.team_node}
                      onChange={(e) => setForm({ ...form, team_node: e.target.value })} />
                  </Field>
                </>}
              </div>
            </details>
          </div>
          <div>
            {gcpTarget && (
              <div className="mb-4">
                <span className="label">Platform</span>
                <div className="flex gap-2">
                  <Button type="button" variant={isGcp ? undefined : 'primary'}
                    onClick={() => setForm({ ...form, platform: 'proxmox' })}>Proxmox</Button>
                  <Button type="button" variant={isGcp ? 'primary' : undefined}
                    onClick={() => setForm({ ...form, platform: 'gcp', nodes: [], scoring_vmid: '',
                                             engine_node: '', team_node: '' })}>Google Cloud</Button>
                </div>
              </div>
            )}
            {isGcp ? (
              <div>
                <span className="label">GCP target</span>
                <div className="flex items-center gap-3 rounded-lg border border-line bg-sunken/50 px-3 py-2 text-sm">
                  {gcpTarget ? <>
                    <span className="font-mono">{gcpTarget.name}</span>
                    <span className="font-mono text-[11px] text-faint">{gcpTarget.project}/{gcpTarget.zone}</span>
                    {!gcpTarget.has_credentials && <span className="chip bg-danger-soft px-2 py-0.5 text-danger">no key</span>}
                  </> : <span className="text-danger">No gcp target in the node catalog.</span>}
                </div>
              </div>
            ) : <>
              <span className="label">Proxmox placement</span>
              <div className="space-y-2">
                {!proxmoxNodes.length && <p className="text-xs text-faint">The node catalog is empty — add hosts on a competition page; this deploy then uses the service .env node.</p>}
                {proxmoxNodes.map((n) => (
                  <label key={n.name} className="flex items-center gap-3 rounded-lg border border-line bg-sunken/50 px-3 py-2 text-sm">
                    <input type="checkbox" checked={form.nodes.includes(n.name)} onChange={() => toggleNode(n.name)} />
                    <span className="font-mono">{n.name}</span>
                    {!n.has_token && <span className="chip bg-danger-soft px-2 py-0.5 text-danger">no token</span>}
                    <span className="ml-auto font-mono text-[11px] text-faint">{n.node}/{n.datastore}</span>
                  </label>
                ))}
                {!!selected.length && <>
                  <Field label="Engine node"><select className={inputCls} value={form.engine_node} onChange={(e) => setForm({ ...form, engine_node: e.target.value })}>
                    <option value="">Auto — node hosting the most teams</option>
                    {selected.map((n) => <option key={n.name} value={n.name}>{n.name}</option>)}
                  </select></Field>
                </>}
              </div>
              <span className="mt-1 block text-xs text-faint">{selected.length ? 'The engine node hosts the scoring engine; teams fill the selected nodes in order.' : 'Nothing selected — the run falls back to the service .env (single node).'}</span>
            </>}
          </div>
        </div>
        <div className="flex justify-end gap-3 pt-1">
          <Button type="button" onClick={onClose}>Cancel</Button>
          <Button variant="primary" disabled={submitting || !form.comp_id || (!!detail && !boxes.length)
            || (isGcp && !gcpTarget?.has_credentials)}>
            <Icon name="rocket" />{submitting ? 'Deploying…' : `Deploy ${teams} team${teams === 1 ? '' : 's'}`}
          </Button>
        </div>
      </form>
    </Modal>
  )
}

// The generic run picker, kept for callers that offer more than deploy. Lifecycle and
// team-removal kinds need fields this form does not carry — they belong on the range page.
function GenericRunModal({ open, onClose, comps, initial = {}, onSubmitted, allowedActions }) {
  const [form, setForm] = useState({ comp_id: '', action: 'deploy', engine_ref: '', teams: 2, scoring_vmid: '' })
  const [err, setErr] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const busy = useRef(false)
  useEffect(() => {
    if (open) {
      setForm({ comp_id: '', engine_ref: '', teams: 2, scoring_vmid: '', ...initial,
        action: allowedActions.includes(initial.action) ? initial.action : allowedActions[0] || 'deploy',
      })
      setErr(null); setSubmitting(false); busy.current = false
    }
  }, [open]) // eslint-disable-line react-hooks/exhaustive-deps
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const submit = async (e) => {
    e.preventDefault()
    if (busy.current) return
    busy.current = true; setSubmitting(true)
    try {
      const run = await api.submitRun({
        comp_id: form.comp_id,
        action: form.action,
        engine_ref: form.engine_ref,
        teams: Number(form.teams) || 0,
        scoring_vmid: form.scoring_vmid ? Number(form.scoring_vmid) : null,
      })
      onSubmitted?.(run)
      onClose()
    } catch (e2) { setErr(e2) }
    finally { busy.current = false; setSubmitting(false) }
  }
  return (
    <Modal open={open} onClose={onClose} title="New run">
      <form onSubmit={submit} className="space-y-4">
        <ErrorBanner error={err} />
        <Field label="Competition">
          <select className={inputCls} value={form.comp_id} onChange={set('comp_id')} required autoFocus>
            <option value="" disabled>Choose a competition…</option>
            {(comps || []).map((c) => <option key={c.id} value={c.id}>{c.name} ({c.id})</option>)}
          </select>
        </Field>
        <Field label="Action" hint="Scrim, redeploy and teardown options (teams to target, per-box modes) live on the competition and run pages.">
          <select className={inputCls} value={form.action} onChange={set('action')}>
            {allowedActions.map((a) => <option key={a} value={a}>{ACTION_LABEL[a]}</option>)}
          </select>
        </Field>
        <div className="grid grid-cols-3 gap-4">
          <Field label="Engine ref" hint="Branch, SHA or tag; empty uses the service's own pin">
            <input className={`${inputCls} font-mono`} value={form.engine_ref} onChange={set('engine_ref')} placeholder="main" />
          </Field>
          <Field label="Teams"><Stepper value={form.teams} onChange={(v) => setForm({ ...form, teams: v })} /></Field>
          <Field label="Engine VMID" hint="Free Proxmox VMID">
            <input inputMode="numeric" className={`${inputCls} font-mono`} value={form.scoring_vmid} placeholder="auto"
              onChange={(e) => setForm({ ...form, scoring_vmid: e.target.value.replace(/\D/g, '') })} />
          </Field>
        </div>
        <div className="flex justify-end gap-3 pt-2">
          <Button type="button" onClick={onClose}>Cancel</Button>
          <Button variant="primary" disabled={submitting || !form.comp_id}><Icon name="rocket" />{submitting ? 'Submitting…' : 'Submit run'}</Button>
        </div>
      </form>
    </Modal>
  )
}

// "Reset a box…" — redeploy action with box/team/mode fields. Box and team are pickers, not
// free text: the driver's --boxes/--teams take comma lists ("2" or "team2,team3"), and a
// typo used to silently widen a per-box reset to every team on the range.
export const REDEPLOY_MODES = ['reset', 'rebuild', 'rollback-ready', 'rollback-base', 'reconfigure', 'resync', 'engine-recovery']

const MODE_HINT = {
  reset: 'Re-provision the box in place — config and misconfigs are re-applied.',
  rebuild: 'Delete the VM and build it fresh from its template.',
  'rollback-ready': 'Roll back to the last known-good (ready) snapshot.',
  'rollback-base': 'Roll back to the pristine base snapshot.',
  reconfigure: 'Re-run configuration management without touching the VM itself.',
  resync: 'Re-sync the box state to what the range expects, no rebuild.',
  'engine-recovery': 'Recover the scoring engine VM, not a team box.',
}

// One team chip per deployed team; with no inventory, plain numbers from the run's params.
function teamChoices(run, inventoryTeams) {
  if (inventoryTeams?.length) return inventoryTeams.map((t) => ({ value: t.identifier || t.key, label: t.key }))
  const n = Number(run?.params?.teams) || 0
  return n > 0 ? Array.from({ length: n }, (_, i) => ({ value: String(i + 1), label: `team ${i + 1}` })) : []
}

export function ResetBoxModal({ open, onClose, run, range, initial = {}, teams, onSubmitted, disabled = false }) {
  const [form, setForm] = useState({ box: '', team: '', mode: 'reset' })
  const [boxes, setBoxes] = useState([])
  const [err, setErr] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const busy = useRef(false)
  const toast = useToast()
  const compId = range?.comp_id || run?.comp_id
  useEffect(() => {
    if (!open) return
    let active = true
    setForm({ box: '', team: '', mode: 'reset', ...initial })
    setErr(null); setBoxes([]); setSubmitting(false); busy.current = false
    const recorded = [...new Set((teams || []).flatMap((team) => (team.boxes || []).map((box) => box.name)))].map((name) => ({ name }))
    if (teams) setBoxes(recorded)
    else if (compId) api.comp(compId)
      .then((c) => { if (active) setBoxes(c.boxes || []) })
      .catch((e) => { if (active) setErr(e) })
    return () => { active = false }
  }, [open, compId]) // eslint-disable-line react-hooks/exhaustive-deps
  // engine-recovery recovers the engine VM, not a team box: it cannot be combined with a
  // team/box target (the per-team recovery menu excludes it for the same reason).
  useEffect(() => {
    if (open && (form.team || form.box) && form.mode === 'engine-recovery') {
      setForm((f) => ({ ...f, mode: 'reset' }))
    }
  }, [open, form.team, form.box, form.mode])
  const modes = form.team || form.box ? REDEPLOY_MODES.filter((m) => m !== 'engine-recovery') : REDEPLOY_MODES
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const toggle = (k, v) => {
    const cur = form[k] ? form[k].split(',').filter(Boolean) : []
    const next = cur.includes(v) ? cur.filter((x) => x !== v) : [...cur, v]
    setForm({ ...form, [k]: next.join(',') })
  }
  const picked = (k) => (form[k] ? form[k].split(',').filter(Boolean) : [])
  const submit = async (e) => {
    e.preventDefault()
    // The range can start deploying/tearing down (or retire) while this modal is open.
    if (disabled) { setErr(new Error('This range is busy or retired; close this and try again once it settles.')); return }
    if (busy.current) return
    busy.current = true; setSubmitting(true)
    try {
      const r = await api.submitRun(rangeActionBody(actionRange(run, range), 'redeploy', {
        boxes: form.box, teams: form.team, mode: form.mode,
      }))
      toast(`Redeploy submitted · ${r.id}`)
      onSubmitted?.(r)
      onClose()
      return r
    } catch (e2) { setErr(e2) }
    finally { busy.current = false; setSubmitting(false) }
  }
  const boxNames = boxes.map((b) => b.name)
  const teamOpts = teamChoices(run, teams)
  const Chip = ({ k, v, label }) => (
    <button type="button" onClick={() => toggle(k, v)}
      className={`chip border px-2.5 py-1 font-mono text-xs transition ${picked(k).includes(v) ? 'border-accent/40 bg-accent-soft text-accent' : 'border-line bg-surface text-muted hover:text-fg'}`}>
      {label || v}
    </button>
  )
  return (
    <Modal open={open} onClose={onClose} title="Reset a box">
      <form onSubmit={submit} className="space-y-4">
        <ErrorBanner error={err} />
        <Field label="Boxes" hint={picked('box').length ? `--boxes ${form.box}`
          : picked('team').length ? 'None picked — every box of the selected teams is reset.'
            : 'None picked — pick a box and/or a team to scope the reset.'}>
          <div className="flex flex-wrap gap-1.5 rounded-xl border border-line bg-sunken/50 p-2.5">
            {boxNames.map((n) => <Chip key={n} k="box" v={n} />)}
            {!boxNames.length && <span className="text-xs text-faint">No boxes available in this inventory.</span>}
          </div>
        </Field>
        <Field label="Teams" hint={picked('team').length ? `--teams ${form.team}`
          : picked('box').length ? 'None picked — the picked boxes are reset for every team.'
            : 'None picked — pick at least one box or team.'}>
          <div className="flex flex-wrap gap-1.5 rounded-xl border border-line bg-sunken/50 p-2.5">
            {teamOpts.map((t) => <Chip key={t.value} k="team" v={t.value} label={t.label} />)}
            {!teamOpts.length && (
              <input className={`${inputCls} font-mono`} value={form.team} onChange={set('team')} placeholder="e.g. 2 or team2,team3" />
            )}
          </div>
        </Field>
        <Field label="Mode" hint={MODE_HINT[form.mode]}>
          <select className={inputCls} value={form.mode} onChange={set('mode')}>
            {modes.map((m) => <option key={m} value={m}>{m}</option>)}
          </select>
        </Field>
        <div className="flex justify-end gap-3 pt-2">
          <Button type="button" onClick={onClose}>Cancel</Button>
          <Button variant="primary" disabled={disabled || submitting || (!form.box && !form.team)}><Icon name="play" />{submitting ? 'Submitting…' : 'Submit redeploy'}</Button>
        </div>
      </form>
    </Modal>
  )
}
