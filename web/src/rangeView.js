const IN_FLIGHT = new Set(['queued', 'running', 'pausing', 'paused'])

export const isOperating = (run) => !!run && IN_FLIGHT.has(run.state)
export const rangeTitle = (range) => range.name || range.comp_id
export const shortRangeId = (range) => range.deploy_run_id || range.id

export function infrastructureLabel(range) {
  if (range.state === 'retired') return 'Retired'
  if (range.has_recorded_vms) return 'Infrastructure recorded'
  if (range.state === 'teardown_failed') return 'Teardown incomplete'
  if ((range.active_runs || range.runs || []).some(isOperating)) return 'Provisioning / operating'
  return 'No infrastructure recorded'
}

// A degradation or run error is written by a driver for a log, not for a chip: it can be a
// whole traceback, a JSON blob, or a urllib warning wrapped around the real failure. Pick the
// line that actually says what broke and cap it, so "Needs attention" stays readable and one
// bad record cannot cover the board.
const ANSI = /\x1b\[[0-9;]*m/g
const FAILURE_LINE = /(?:^|\s)[A-Za-z_][\w.]*Error(?::|$)/
export function cleanMessage(value, max = 220) {
  const raw = typeof value === 'string' ? value : value?.message || value?.reason || value?.detail || (value == null ? '' : JSON.stringify(value))
  let text = String(raw || '').replace(ANSI, '').trim()
  if (!text) return ''
  if (text.startsWith('{')) {
    try {
      const data = JSON.parse(text)
      if (data && typeof data === 'object') {
        const rows = data.items || data.results || []
        const first = (Array.isArray(rows) ? rows : []).find((row) => row && row.detail)?.detail
        const missing = Array.isArray(data.missing) ? data.missing : []
        const steps = data.steps && typeof data.steps === 'object'
          ? Object.entries(data.steps).map(([step, count]) => `${step} ${count}`).join(' · ')
          : ''
        const summary = [first || data.detail || data.message || data.error,
          data.ok === false ? 'check failed' : '',
          missing.length ? `missing ${missing.slice(0, 6).join(', ')}${missing.length > 6 ? '…' : ''}` : '',
          steps].filter(Boolean).join(' — ')
        if (summary) text = summary
      }
    } catch { /* not JSON after all */ }
  }
  const lines = text.split('\n').map((line) => line.trim()).filter(Boolean)
  const failure = [...lines].reverse().find((line) => FAILURE_LINE.test(line))
  let out = (failure || lines[0] || '').replace(/\s+/g, ' ').trim()
  if (out.length > max) out = `${out.slice(0, max - 1).trimEnd()}…`
  return out
}

export function degradationMessage(item) {
  if (typeof item === 'string') return cleanMessage(item)
  const what = item?.what ? `${item.what}: ` : ''
  return `${what}${cleanMessage(item?.detail || item?.message || item?.reason || item)}`
}

export function rangeIssues(range) {
  const issues = []
  if (range.pending_requests) issues.push({ kind: 'requests', message: `${range.pending_requests} reset request${range.pending_requests === 1 ? '' : 's'} awaiting review` })
  for (const item of range.degradations || []) {
    issues.push({ kind: 'degradation', message: degradationMessage(item) })
  }
  const destroy = range.latest_destroy || range.runs?.find((run) => run.action === 'destroy')
  if (destroy && ['failed', 'cancelled'].includes(destroy.state) && range.state !== 'retired') {
    issues.push({ kind: 'teardown', message: 'Teardown did not complete. Review its output before retrying.', run_id: destroy.id })
  } else if (range.state === 'teardown_failed') {
    issues.push({ kind: 'teardown', message: 'Teardown is incomplete; resources may remain.' })
  }
  const latest = range.latest_run || range.runs?.[0]
  if (latest?.state === 'failed' && latest.id !== destroy?.id) {
    const reason = cleanMessage(latest.error, 160)
    issues.push({ kind: 'operation', message: `${latest.action} failed${latest.returncode != null ? ` (exit ${latest.returncode})` : ''}${reason ? ` — ${reason}` : ''}.`, run_id: latest.id })
  }
  return issues
}

const ACTION_NAME = { deploy: 'Deploying', scrim: 'Scrim running', verify: 'Verifying', destroy: 'Tearing down', redeploy: 'Resetting boxes', delete_team: 'Removing a team', start: 'Starting competition', freeze: 'Pausing scoring', resume: 'Resuming scoring', end: 'Ending competition' }

// Operations after which the cached scoring observation is guaranteed stale. A verify,
// redeploy or team removal does not change the clock, so its chip stays.
const SCORING_OPERATIONS = new Set(['deploy', 'start', 'freeze', 'resume', 'end', 'destroy'])

// The board's cached engine observation (scoring_cache): what a card's scoring
// chip says. Null when there is nothing to show — no poll, or the range is retired.
export function scoringChip(range) {
  const scoring = range.scoring
  if (!scoring || range.state === 'retired') return null
  // The cache lags a state change by up to its TTL, so during a deploy or a lifecycle
  // operation it can still say "ready"/"scoring" while the card's hero says "Deploying" or
  // "Starting competition". Two contradictory labels on one card is worse than one: the
  // hero already names the operation, and the first poll after it lands tells the truth.
  if ((range.active_runs || []).some((run) => SCORING_OPERATIONS.has(run.action))) return null
  if (scoring.state === 'running') return { tone: 'active', label: scoring.round > 0 ? `Scoring · round ${scoring.round}` : 'Scoring' }
  if (scoring.state === 'paused') return { tone: 'muted', label: 'Scoring paused' }
  if (scoring.state === 'ready') return { tone: 'ok', label: 'Ready to start' }
  if (scoring.state === 'ended') return { tone: 'muted', label: 'Competition ended' }
  return { tone: 'danger', label: 'Engine unreachable' }
}

// The one line a card leads with: a problem, else the live operation, else cached
// scoring, else pending requests, else the recorded state. Those recorded flags are
// workspace records, not an engine observation — scoring above them is the poll.
export function heroStatus(range) {
  const base = `/ranges/${range.id}`
  if (range.state === 'retired') return { kind: 'state', tone: 'muted', label: 'Retired', to: base }
  const issue = rangeIssues(range).find((item) => item.kind === 'teardown' || item.kind === 'operation')
  if (issue) return { kind: 'danger', tone: 'danger', label: issue.kind === 'teardown' ? 'Teardown incomplete' : 'Operation failed', issue, to: issue.run_id ? `${base}/activity?operation=${issue.run_id}` : `${base}/infrastructure` }
  const run = (range.active_runs || [])[0]
  if (run) return { kind: 'operation', tone: 'active', run, label: ACTION_NAME[run.action] || run.action, to: `${base}/activity?operation=${run.id}` }
  const scoring = scoringChip(range)
  if (scoring) return { kind: 'scoring', tone: scoring.tone, label: scoring.label, to: base }
  if (range.pending_requests) return { kind: 'attention', tone: 'danger', label: `${range.pending_requests} reset request${range.pending_requests === 1 ? '' : 's'} pending`, to: `${base}/teams` }
  if (range.state === 'failed') return { kind: 'danger', tone: 'danger', label: 'Deploy failed', to: base }
  const event = range.event || {}
  if (event.ended) return { kind: 'state', tone: 'muted', label: 'Competition ended', to: base }
  if (range.has_recorded_vms) return { kind: 'state', tone: 'ok', label: 'Deployed', detail: event.hold_start ? 'Deployed with the start held for an operator' : '', to: base }
  return { kind: 'state', tone: 'muted', label: infrastructureLabel(range), to: base }
}

// The one-line text status (comp page, deep links): the hero plus the run's held /
// queued qualifier and stage, which a card shows through its progress bar instead.
export function rangeStatus(range) {
  const hero = heroStatus(range)
  if (hero.kind !== 'operation') return hero
  const run = hero.run
  const held = run.state === 'paused' || run.state === 'pausing'
  return { ...hero, label: `${hero.label}${held ? ' · held' : run.state === 'queued' ? ' · queued' : ''}`, detail: run.stage || '' }
}

// Reconcile the board's in-flight rows against the run queue (GET /api/runs).
// The board poll is a BACKGROUND fetch: when its token went stale it kept serving the
// last good observation, and a run stayed 'running' on the board after its process had
// exited (2026-11-06 audit). The run queue is the truth for a run's state, so a board
// row the queue reports terminal is dropped from `active_runs` (the card falls back to
// its recorded-state hero), and rows the queue still carries take the queue's state.
// A queue that never loaded (null) or lacks the run changes nothing — absence from the
// queue is not proof, the queue may be filtered mid-load.
export function reconcileBoard(board, queue) {
  if (!queue?.length) return board
  const stateById = new Map(queue.map((run) => [run.id, run]))
  return board.map((range) => {
    if (!range.active_runs?.length) return range
    const active = range.active_runs
      .map((run) => stateById.get(run.id) || run)
      .filter((run) => isOperating(run))
    if (active.length === range.active_runs.length) return range
    return { ...range, active_runs: active }
  })
}

export function filterCounts(ranges) {
  const live = ranges.filter((range) => range.live)
  return {
    all: live.length,
    attention: live.filter((range) => rangeIssues(range).length).length,
    operating: live.filter((range) => (range.active_runs || []).length).length,
  }
}

export function filterRanges(ranges, query = '', filter = 'all') {
  const needle = query.trim().toLowerCase()
  return ranges.filter((range) => {
    if (!range.live) return false
    if (filter === 'attention' && !rangeIssues(range).length) return false
    if (filter === 'operating' && !(range.active_runs || []).length) return false
    return !needle || [range.name, range.comp_id, range.id, range.deploy_run_id, range.engine_ip, ...(range.nodes || [])].filter(Boolean).join(' ').toLowerCase().includes(needle)
  }).sort((a, b) => Number(!!rangeIssues(b).length) - Number(!!rangeIssues(a).length)
    || Number(!!b.active_runs?.length) - Number(!!a.active_runs?.length)
    || new Date(b.latest_run?.created_at || 0) - new Date(a.latest_run?.created_at || 0))
}

export function detailSummary(range) {
  const inventory = range.inventory || {}
  const runs = range.runs || []
  const nodes = new Set()
  for (const team of inventory.teams || []) for (const box of team.boxes || []) if (box.node) nodes.add(box.node)
  for (const machine of Object.values(inventory.machines || {}).flat()) if (machine?.node) nodes.add(machine.node)
  return {
    ...range,
    has_recorded_vms: range.has_recorded_vms ?? ((inventory.counts?.boxes || 0) > 0 || !!inventory.machines?.scoring_engine?.vmid),
    counts: inventory.counts || {},
    // The range's own platform record (one range, one platform); a pre-split workspace is
    // proxmox. The inventory mirrors it so either source answers.
    platform: range.platform || inventory.platform || inventory.range?.platform || 'proxmox',
    endpoint: range.endpoint || inventory.range?.endpoint || inventory.deploy?.endpoint,
    gcp: range.gcp || inventory.range?.gcp,
    nodes: range.nodes || [...nodes].sort(),
    engine_ip: range.engine_ip || inventory.machines?.scoring_engine?.mgmt_ip,
    degradations: inventory.deploy?.degradations || [],
    pending_requests: (range.requests || []).filter((request) => request.status === 'pending').length,
    active_runs: runs.filter(isOperating),
    latest_run: runs[0],
    latest_destroy: runs.find((run) => run.action === 'destroy'),
  }
}
