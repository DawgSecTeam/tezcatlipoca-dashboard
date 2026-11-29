import { describe, expect, it } from 'vitest'
import { cleanMessage, degradationMessage, detailSummary, filterRanges, heroStatus, infrastructureLabel, rangeIssues, rangeStatus, reconcileBoard, scoringChip } from './rangeView'

const base = { id: 'range-a', comp_id: 'same', live: true, state: 'live', has_recorded_vms: true, active_runs: [], latest_run: { id: 'deploy-a', action: 'deploy', state: 'succeeded' } }

describe('range presentation', () => {
  it('does not call verify or paused operations a building range', () => {
    expect(infrastructureLabel({ ...base, state: 'building', active_runs: [{ action: 'verify', state: 'running' }] })).toBe('Infrastructure recorded')
  })
  it('prioritizes failed teardown even while recorded infrastructure remains', () => {
    const failed = { ...base, latest_destroy: { id: 'destroy-a', action: 'destroy', state: 'failed' } }
    expect(rangeIssues(failed)[0].kind).toBe('teardown')
    expect(filterRanges([base, { ...failed, id: 'range-b' }]).map((r) => r.id)).toEqual(['range-b', 'range-a'])
  })
  it('searches stable identity and placement, retaining same-competition ranges', () => {
    const other = { ...base, id: 'range-b', nodes: ['pmx2'], engine_ip: '10.0.0.8' }
    expect(filterRanges([base, other])).toHaveLength(2)
    expect(filterRanges([base, other], 'pmx2')).toEqual([other])
    expect(filterRanges([base, other], '10.0.0.8')).toEqual([other])
    expect(filterRanges([base], '', 'operating')).toEqual([])
  })
  it('uses recorded counts instead of operation selector/default teams', () => {
    const summary = detailSummary({ ...base, teams: 10, runs: [{ params: { teams: 2 }, state: 'succeeded' }], inventory: { counts: { teams: 1, boxes: 4 }, deploy: { degradations: ['partial seed'] }, teams: [] }, requests: [{ status: 'pending' }, { status: 'denied' }] })
    expect(summary.counts.teams).toBe(1)
    expect(summary.pending_requests).toBe(1)
    expect(rangeIssues(summary).map((item) => item.kind)).toEqual(['requests', 'degradation'])
  })
  it('carries the range platform and its gcp identity', () => {
    const gcp = detailSummary({ ...base, platform: 'gcp', endpoint: 'gcp://proj/us-central1-a',
      gcp: { project: 'proj', zone: 'us-central1-a' }, inventory: {} })
    expect(gcp.platform).toBe('gcp')
    expect(gcp.endpoint).toBe('gcp://proj/us-central1-a')
    expect(gcp.gcp).toEqual({ project: 'proj', zone: 'us-central1-a' })
    // A pre-split workspace records no platform; it is a proxmox range.
    expect(detailSummary({ ...base, inventory: {} }).platform).toBe('proxmox')
  })
  it('never claims recorded VMs the inventory does not show', () => {
    const { has_recorded_vms, ...withoutFlag } = base
    expect(detailSummary({ ...withoutFlag, state: 'live', inventory: {} }).has_recorded_vms).toBe(false)
    expect(detailSummary({ ...withoutFlag, state: 'live', inventory: { counts: { boxes: 2 } } }).has_recorded_vms).toBe(true)
    expect(detailSummary({ ...withoutFlag, state: 'live', inventory: { machines: { scoring_engine: { vmid: 900 } } } }).has_recorded_vms).toBe(true)
  })
  it('folds a traceback or JSON warning down to the line that says what broke', () => {
    const traceback = 'Traceback (most recent call last):\n  File "/x.py", line 1\n    boom\nPermissionError: [Errno 13] Permission denied: /var/lib/tlaloc'
    expect(cleanMessage(traceback)).toBe('PermissionError: [Errno 13] Permission denied: /var/lib/tlaloc')
    const wrapped = 'eRequestWarning: Unverified HTTPS request\n  warnings.warn(\ntlaloc: C2Error: POST /api/v1.4/payload/ -> HTTP 404'
    expect(cleanMessage(wrapped)).toBe('tlaloc: C2Error: POST /api/v1.4/payload/ -> HTTP 404')
    expect(cleanMessage('{"ok": false, "missing": ["c2.base_url", "red.depth"]}')).toBe('check failed — missing c2.base_url, red.depth')
    expect(cleanMessage({ what: 'repair', detail: 'web01 lagged' })).toBe('web01 lagged')
    expect(cleanMessage('x'.repeat(500)).endsWith('…')).toBe(true)
    expect(cleanMessage('x'.repeat(500)).length).toBe(220)
  })
  it('labels a structured degradation with what failed and keeps the chip short', () => {
    expect(degradationMessage({ what: 'tlaloc_c2_prep', detail: 'line one\nC2Error: HTTP 404' })).toBe('tlaloc_c2_prep: C2Error: HTTP 404')
    expect(degradationMessage('plain warning')).toBe('plain warning')
    expect(degradationMessage({ what: 'assume_breach_seed', detail: '{"ok": false, "steps": {"access": 0, "root": 0}}' })).toBe('assume_breach_seed: check failed — access 0 · root 0')
  })
  it('includes a failed operation reason when the record carries one', () => {
    const issue = rangeIssues({ ...base, latest_run: { id: 'run-a', action: 'scrim', state: 'failed', error: 'RuntimeError: compose up failed' } })[0]
    expect(issue.message).toBe('scrim failed — RuntimeError: compose up failed.')
  })
  it('picks one status: failures, then operations, then requests, then recorded event state', () => {
    const failed = { ...base, latest_destroy: { id: 'destroy-a', action: 'destroy', state: 'failed' }, pending_requests: 2, active_runs: [{ id: 'v', action: 'verify', state: 'running' }] }
    expect(rangeStatus(failed)).toMatchObject({ tone: 'danger', label: 'Teardown incomplete', to: '/ranges/range-a/activity?operation=destroy-a' })
    expect(rangeStatus({ ...base, pending_requests: 2, active_runs: [{ id: 'd', action: 'deploy', state: 'paused', stage: 'phase 4' }] })).toMatchObject({ label: 'Deploying · held', detail: 'phase 4' })
    expect(rangeStatus({ ...base, pending_requests: 2 })).toMatchObject({ label: '2 reset requests pending', to: '/ranges/range-a/teams' })
    expect(rangeStatus({ ...base, event: { ended: true } }).label).toBe('Competition ended')
    expect(rangeStatus(base).label).toBe('Deployed')
  })
  it('shows cached scoring above requests and recorded state, but below a live operation', () => {
    expect(heroStatus({ ...base, scoring: { state: 'running', round: 3, reachable: true }, pending_requests: 2 }).label).toBe('Scoring · round 3')
    expect(heroStatus({ ...base, scoring: { state: 'paused', round: 3, reachable: true } }).label).toBe('Scoring paused')
    expect(heroStatus({ ...base, scoring: { state: 'ready', reachable: true } }).label).toBe('Ready to start')
    expect(heroStatus({ ...base, scoring: { state: 'unknown', round: 0, reachable: false } }).label).toBe('Engine unreachable')
    expect(heroStatus(base).label).toBe('Deployed') // no cached observation: recorded state
    expect(heroStatus({ ...base, scoring: { state: 'running', round: 1, reachable: true }, active_runs: [{ id: 'r', action: 'redeploy', state: 'running' }] }).kind).toBe('operation')
  })
  it('withholds the stale scoring chip while an operation that changes scoring runs', () => {
    const scoring = { state: 'ready', reachable: true }
    for (const action of ['deploy', 'start', 'freeze', 'resume', 'end', 'destroy']) {
      expect(scoringChip({ ...base, active_runs: [{ id: 'x', action, state: 'running' }], scoring })).toBeNull()
    }
    // verify and a box reset do not move the clock, so their observation is still current
    expect(scoringChip({ ...base, active_runs: [{ id: 'v', action: 'verify', state: 'running' }], scoring }).label).toBe('Ready to start')
    expect(scoringChip({ ...base, scoring }).label).toBe('Ready to start')
  })
})

describe('reconcileBoard: the run queue outranks a cached board observation', () => {
  const boardRange = (active) => ({ id: 'r', live: true, state: 'building', active_runs: active })
  it('drops runs the queue reports terminal and follows the states it still has', () => {
    const board = [boardRange([
      { id: 'run-a', action: 'deploy', state: 'running' },
      { id: 'run-b', action: 'verify', state: 'running' },
    ])]
    // The driver for run-a exited while the board's background poll was stale; run-b is
    // genuinely held.
    const out = reconcileBoard(board, [
      { id: 'run-a', state: 'succeeded' },
      { id: 'run-b', state: 'paused' },
    ])
    expect(out[0].active_runs.map((r) => r.id)).toEqual(['run-b'])
    expect(out[0].active_runs[0].state).toBe('paused')
  })
  it('changes nothing when the queue never loaded or does not carry the run', () => {
    const board = [boardRange([{ id: 'run-a', action: 'deploy', state: 'running' }])]
    expect(reconcileBoard(board, null)).toBe(board)
    expect(reconcileBoard(board, [])).toBe(board)
    expect(reconcileBoard(board, [{ id: 'other', state: 'succeeded' }])[0].active_runs).toHaveLength(1)
  })
  it('is identity-stable when nothing reconciles', () => {
    const board = [boardRange([{ id: 'run-a', action: 'deploy', state: 'running' }])]
    expect(reconcileBoard(board, [{ id: 'run-a', state: 'running' }])[0]).toBe(board[0])
  })
})
