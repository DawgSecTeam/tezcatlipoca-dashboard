// Range overview command deck: scoring lifecycle controls paired side-by-side with
// external tools and revealable credentials. Rendered as two balanced cards on Overview
// so non-overview tabs (Teams, Infrastructure, Activity, Evidence) get full viewport height.
import { useRef, useState } from 'react'
import { api } from '../api'
import { Button, Card, ErrorBanner, Spinner } from './ui'
import { Icon, useConfirm, useToast } from './kit'
import { Cred } from './CompetitionPanel'
import { rangeActionBody } from '../rangeModel'

const STATE_TEXT = { ready: 'Ready to start', running: 'Scoring', paused: 'Scoring paused', ended: 'Competition ended', unknown: 'Engine unreachable', deploying: 'Deploying' }
const STATE_CLS = {
  ready: 'bg-accent-soft text-accent', running: 'bg-accent-soft text-accent',
  paused: 'bg-warn-soft text-warn', ended: 'bg-sunken text-faint', unknown: 'bg-danger-soft text-danger',
  deploying: 'bg-accent-soft text-accent',
}
const TOOL_TEXT = { scoreboard: 'Scoreboard', admin: 'Admin', announcements: 'Announcements', injects: 'Injects', portal: 'Team portal' }
const LIVE_RUN_STATES = new Set(['queued', 'running', 'pausing', 'paused'])

export default function RangeCommandBar({ range, competition, onSubmitted, disabled = false }) {
  const view = competition.view
  const loading = !view && !competition.error
  const retired = range.state === 'retired'
  const deploying = !!range.deploying || !!view?.deploying || view?.state === 'deploying'
    || (range.runs || []).some((run) => run.action === 'deploy' && LIVE_RUN_STATES.has(run.state))
  const settled = range.settled !== undefined
    ? !!range.settled
    : !deploying && !(range.runs || []).some((run) => LIVE_RUN_STATES.has(run.state))
  const scrimRunning = (range.runs || []).some((run) => run.action === 'scrim' && LIVE_RUN_STATES.has(run.state))
  const noEngine = range.has_recorded_vms === false && range.state !== 'building'
  const torn = ['failed', 'teardown_failed'].includes(range.state)
  const missingIdentity = !range.comp_id || !range.engine_ref
  const [pending, setPending] = useState(null)
  const [submitError, setSubmitError] = useState(null)
  const busy = useRef(false)
  const confirm = useConfirm()
  const toast = useToast()
  const blocked = disabled || retired || torn || noEngine || missingIdentity || !!competition.error || !!pending || loading

  const submit = async (action) => {
    if (blocked || busy.current) return
    busy.current = true
    setPending(action)
    setSubmitError(null)
    try {
      const created = await api.submitRun(rangeActionBody(range, action))
      toast(`Operation ${created.id} submitted`)
      onSubmitted?.(created)
    } catch (error) {
      setSubmitError(error)
    } finally {
      busy.current = false
      setPending(null)
    }
  }

  const end = async () => {
    if (blocked) return
    const ok = await confirm({
      title: 'End this range’s competition?',
      body: <>Captures the final scoreboard and inject state into this workspace's evidence directory, then freezes scoring. This is terminal; starting again requires a deliberate reset-event.</>,
      confirm: 'End the competition', danger: true,
    })
    if (ok) await submit('end')
  }

  const state = view?.state
  const round = view?.engine?.last_round?.ID
  const links = Object.entries(view?.links || {})
    .filter(([name]) => TOOL_TEXT[name] && (name === 'portal' || view?.reachable !== false))
  const creds = range.has_recorded_vms === false ? []
    : [view?.creds?.admin && ['admin', view.creds.admin], view?.creds?.inject && ['inject', view.creds.inject]].filter(Boolean)

  if (deploying || !settled) return null

  if (retired) {
    const kept = range.kept_templates || []
    return (
      <Card className="flex flex-wrap items-center gap-3 px-5 py-3.5 text-sm text-muted">
        <Icon name="trash" className="h-4 w-4 shrink-0 text-faint" />
        {range.reclaimable_templates
          ? <span>This range is retired, but it still records this competition's kept templates{kept.length ? ` (vmids ${kept.map((template) => template.vmid).join(', ')})` : ''}. Destroy it to reclaim them; every other operation is disabled.</span>
          : <span>Competition archived — live scoring polling is stopped for this retired range. Its history and evidence remain available.</span>}
      </Card>
    )
  }

  return (
    <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1.35fr)]">
      {/* Scoring lifecycle card */}
      <Card as="section" className="flex min-w-0 flex-col justify-between p-5" aria-label="Scoring" role="region">
        <div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="label !mb-0">Scoring</span>
            <div className="flex items-center gap-2">
              {round > 0 && <span className="font-mono text-xs text-faint">round {round}</span>}
              {!noEngine && (loading || competition.error) && <Spinner />}
              {noEngine
                ? <span className="chip bg-sunken px-2.5 py-0.5 text-xs text-muted">No engine recorded</span>
                : view && <span className={`chip px-2.5 py-0.5 text-xs ${STATE_CLS[state] || STATE_CLS.unknown}`}>
                    {state === 'running' && <span className="mr-1.5 h-1.5 w-1.5 animate-pulse rounded-full bg-accent" />}
                    {STATE_TEXT[state] || state || 'unknown'}
                  </span>}
            </div>
          </div>

          <div className="mt-3.5 flex flex-wrap items-center gap-2">
            {pending && <p className="text-sm text-accent" role="status">Submitting {pending}…</p>}
            {!noEngine && state === 'ready' && !scrimRunning && <Button variant="primary" disabled={blocked} onClick={() => submit('start')}><Icon name="play" />Start the competition</Button>}
            {!noEngine && state === 'ready' && scrimRunning && <p className="text-sm text-muted">A scrim is running this range; its harness starts the competition itself.</p>}
            {!noEngine && state === 'running' && <Button disabled={blocked} onClick={() => submit('freeze')}><Icon name="pause" />Pause scoring</Button>}
            {!noEngine && state === 'paused' && <Button variant="primary" disabled={blocked} onClick={() => submit('resume')}><Icon name="play" />Resume scoring</Button>}
            {!noEngine && (state === 'running' || state === 'paused') && <Button variant="danger" disabled={blocked} onClick={end}><Icon name="warn" />End</Button>}
            {!noEngine && state === 'ended' && <p className="text-sm text-muted">The event has ended. Its final scoreboard is recorded in the workspace evidence directory.</p>}
            {!noEngine && state === 'unknown' && view && !view.reachable && <p className="text-sm text-muted">The engine is not answering; lifecycle actions are unavailable until it does.</p>}
            {noEngine && <p className="text-sm text-muted">This range records no infrastructure, so there is no engine to drive.</p>}
          </div>
        </div>

        <div className="mt-2">
          <ErrorBanner error={submitError || competition.error} onClose={submitError ? () => setSubmitError(null) : undefined} />
          {range.deploy_failed && !torn && <p className="mt-1.5 text-xs text-danger">The last deploy did not finish. Verify the range before starting the competition.</p>}
          {torn && <p className="mt-1.5 text-xs text-danger">{range.deploy_failed
            ? 'The last deploy did not finish, and this range still holds the VMs and bridge it created. Destroy the range to release them, then redeploy — lifecycle controls stay disabled.'
            : 'This range\'s infrastructure is incomplete — its last teardown did not finish. Retry the teardown before driving the competition.'}</p>}
          {!torn && !noEngine && missingIdentity && <p className="mt-1.5 text-xs text-danger">Lifecycle actions require the range's competition identity and originating engine ref. Refresh the range details before submitting.</p>}
          {!noEngine && view && !view.reachable && state !== 'unknown' && state !== 'ended' && <p className="mt-1.5 text-xs text-muted">The engine is not answering. What shows here is recorded workspace state, not a current engine observation.</p>}
        </div>
      </Card>

      {/* External tools & credentials card */}
      <Card as="section" className="flex min-w-0 flex-col justify-between p-5" aria-label="Tools and credentials" role="region">
        <div>
          <span className="label">Tools & access</span>
          {!!links.length && (
            <div className="flex flex-wrap gap-2">
              {links.map(([name, url]) => (
                <a key={name} href={url} target="_blank" rel="noopener noreferrer" className="btn !px-3 !py-1.5 text-xs">
                  <Icon name={name === 'portal' ? 'boxes' : 'overview'} className="h-3.5 w-3.5 text-muted" />{TOOL_TEXT[name]} ↗
                </a>
              ))}
            </div>
          )}
          {!noEngine && loading && <p className="text-sm text-muted">Checking access details…</p>}
          {!loading && view?.reachable === false && range.has_recorded_vms !== false && !!links.length && (
            <p className="mt-2 text-xs text-muted">The engine is not answering; its admin links open once it does.</p>
          )}
          {!loading && !links.length && <p className="text-xs text-muted">{range.has_recorded_vms === false
            ? 'This range records no infrastructure, so there is no live engine to open.'
            : view && view.reachable === false
              ? 'The engine is not answering; its admin links open once it does.'
              : 'No engine addresses are recorded.'}</p>}
        </div>

        {!!creds.length && (
          <div className="mt-3 flex flex-wrap gap-2 border-t border-line pt-3">
            {creds.map(([label, cred]) => <Cred key={`${label}-${cred.password}`} label={label} {...cred} />)}
          </div>
        )}
      </Card>
    </div>
  )
}
