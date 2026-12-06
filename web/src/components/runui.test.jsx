import React from 'react'
import { act, cleanup, fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, streamRunEvents } from '../api'
import { Evidence, Timeline } from '../pages/Run'
import { EventList, NewRunModal, ResetBoxModal, RunError, StageStrip, useRunActions, useRunEvents, useRunLog } from './runui'

const mocks = vi.hoisted(() => ({ toast: vi.fn(), confirm: vi.fn() }))
vi.mock('../api', () => ({
  api: { submitRun: vi.fn(), comp: vi.fn(), nodes: vi.fn(), runs: vi.fn(), runEvents: vi.fn(), runLog: vi.fn(), runArtifacts: vi.fn(), runArtifactFile: vi.fn() },
  streamRunEvents: vi.fn(),
  // pages/Run (imported below for Evidence/Timeline) subscribes to the token event.
  onTokenChanged: () => () => {},
}))
vi.mock('./kit', async (original) => ({
  ...await original(), useToast: () => mocks.toast, useConfirm: () => mocks.confirm,
}))

const run = { id: 'run-a', comp_id: 'comp-a', engine_ref: 'run-ref', action: 'deploy', run_dir: '/runs/a', params: {} }
const range = { key: '/selected/workspace', comp_id: 'comp-a', engine_ref: 'deploy-ref' }
const created = { id: 'created-followup', action: 'verify' }
const event = (seq, extra = {}) => ({ seq, kind: 'lifecycle', ts: 1800000000 + seq, state: 'running', ...extra })

beforeEach(() => {
  vi.resetAllMocks()
  api.submitRun.mockResolvedValue(created)
  api.comp.mockResolvedValue({ boxes: [{ name: 'web01' }] })
  api.runEvents.mockResolvedValue({ next: 0, events: [] })
  api.runs.mockResolvedValue([])
  mocks.confirm.mockResolvedValue(true)
})
afterEach(() => { cleanup(); vi.useRealTimers() })

describe('range-scoped run actions', () => {
  it('returns the created run, announces its ID and passes it to onChanged', async () => {
    const changed = vi.fn()
    const { result } = renderHook(() => useRunActions(run, changed, range))
    let submitted
    await act(async () => { submitted = await result.current.submit({ action: 'verify', params: { comp_dir: '/wrong' } }) })
    expect(api.submitRun).toHaveBeenCalledWith({
      comp_id: 'comp-a', engine_ref: 'deploy-ref', action: 'verify', params: { comp_dir: range.key },
    })
    expect(submitted).toBe(created)
    expect(changed).toHaveBeenCalledWith(created)
    expect(mocks.toast).toHaveBeenCalledWith(expect.stringContaining(created.id))
  })

  it.each([
    [{ comp_dir: '/synthetic/comp', _destroy_comp_dir: '/older/comp' }, '/synthetic/comp'],
    [{ _destroy_comp_dir: '/acted-on/comp' }, '/acted-on/comp'],
    [{}, '/runs/a/comp'],
  ])('honors synthetic and persisted workspace fallbacks', async (params, workspace) => {
    const { result } = renderHook(() => useRunActions({ ...run, params }, vi.fn()))
    await act(async () => { await result.current.submit({ action: 'destroy' }) })
    expect(api.submitRun.mock.calls[0][0].params.comp_dir).toBe(workspace)
  })

  it('never submits when the workspace cannot be identified', async () => {
    const changed = vi.fn()
    const { result } = renderHook(() => useRunActions({ ...run, run_dir: null }, changed))
    await act(async () => { await result.current.submit({ action: 'verify' }) })
    expect(api.submitRun).not.toHaveBeenCalled()
    expect(changed).not.toHaveBeenCalled()
    expect(mocks.toast).toHaveBeenCalledWith(expect.stringContaining('workspace'), 'error')
  })

  it('scopes reset submissions and returns created records through onSubmitted', async () => {
    const submitted = vi.fn(), close = vi.fn()
    render(<ResetBoxModal open run={run} range={range} initial={{ box: 'web01', team: '102' }} onSubmitted={submitted} onClose={close} />)
    await screen.findByText('web01', { selector: 'button' })
    fireEvent.click(screen.getByRole('button', { name: 'Submit redeploy' }))
    await waitFor(() => expect(submitted).toHaveBeenCalledWith(created))
    expect(api.submitRun).toHaveBeenCalledWith({
      comp_id: 'comp-a', engine_ref: 'deploy-ref', action: 'redeploy',
      params: { boxes: 'web01', teams: '102', mode: 'reset', comp_dir: range.key },
    })
    expect(close).toHaveBeenCalled()
    expect(mocks.toast).toHaveBeenCalledWith(expect.stringContaining(created.id))
  })

  it('constrains deploy-only NewRunModal and forwards the created record', async () => {
    const submitted = vi.fn()
    api.nodes.mockResolvedValue({ nodes: [{ name: 'node-a', node: 'pve-a', datastore: 'local', has_token: true }] })
    render(<NewRunModal open comps={[{ id: 'comp-a', name: 'A' }]} initial={{ comp_id: 'comp-a', action: 'destroy' }} allowedActions={['deploy']} onSubmitted={submitted} onClose={vi.fn()} />)
    expect(screen.getByText('Deploy range')).toBeTruthy()
    expect(screen.queryByRole('option', { name: 'Destroy' })).toBeNull()
    await screen.findByRole('checkbox', { name: /node-a/ })
    fireEvent.click(screen.getByRole('button', { name: 'Deploy 2 teams' }))
    await waitFor(() => expect(submitted).toHaveBeenCalledWith(created))
    expect(api.submitRun).toHaveBeenCalledWith({
      comp_id: 'comp-a', action: 'deploy', engine_ref: '', teams: 2, platform: 'proxmox',
      scoring_vmid: null, engine_node: '', team_node: '', nodes: ['node-a'],
    })
  })

  it('carries start-after-deploy and engine placement choices from the deploy form', async () => {
    api.nodes.mockResolvedValue({ nodes: [{ name: 'node-a', node: 'pve-a', datastore: 'local', has_token: true }, { name: 'node-b', node: 'pve-b', datastore: 'local', has_token: false }] })
    render(<NewRunModal open comps={[{ id: 'comp-a', name: 'A' }]} initial={{ comp_id: 'comp-a' }} allowedActions={['deploy']} onClose={vi.fn()} />)
    await screen.findByRole('checkbox', { name: /node-b/ })
    fireEvent.click(screen.getByRole('checkbox', { name: /Start scoring right after the deploy/ }))
    fireEvent.change(screen.getByLabelText('Engine node'), { target: { value: 'node-a' } })
    fireEvent.click(screen.getByRole('button', { name: /Deploy/ }))
    await waitFor(() => expect(api.submitRun).toHaveBeenCalled())
    const body = api.submitRun.mock.calls[0][0]
    expect(body.params).toEqual({ start_after_deploy: true })
    expect(body.engine_node).toBe('node-a')
    expect(body.nodes).toEqual(['node-a', 'node-b'])
  })
})

describe('durable run event recovery', () => {
  it('replays initial history, catches missed events on reconnect and deduplicates SSE by seq', async () => {
    vi.useFakeTimers()
    const streams = [], received = vi.fn()
    streamRunEvents.mockImplementation((id, onEvent, options) => new Promise((resolve) => {
      streams.push({ id, onEvent, options, resolve })
      options.signal.addEventListener('abort', resolve)
    }))
    api.runEvents.mockResolvedValueOnce({ next: 1, events: [event(1)] })
      .mockResolvedValueOnce({ next: 3, events: [event(2), event(3)] })
      .mockResolvedValue({ next: 5, events: [event(4), event(5)] })
    const { unmount } = renderHook(() => useRunEvents('run-a', received))
    await act(async () => {})
    expect(received.mock.calls.map(([ev]) => ev.seq)).toEqual([1])
    await act(async () => { streams[0].onEvent(event(3)); streams[0].onEvent(event(3)); streams[0].resolve() })
    expect(api.runEvents).toHaveBeenNthCalledWith(2, 'run-a', 1)
    expect(received.mock.calls.map(([ev]) => ev.seq)).toEqual([1, 3, 2])
    await act(async () => { await vi.advanceTimersByTimeAsync(3000) })
    expect(streams).toHaveLength(2)
    expect(api.runEvents).toHaveBeenNthCalledWith(3, 'run-a', 3)
    expect(received.mock.calls.map(([ev]) => ev.seq)).toEqual([1, 3, 2, 4, 5])
    unmount()
    await act(async () => { streams[1].onEvent(event(6)) })
    expect(received).toHaveBeenCalledTimes(5)
  })

  it('retains the durable cursor across failed recovery even after newer SSE arrives', async () => {
    vi.useFakeTimers()
    const streams = [], received = vi.fn()
    streamRunEvents.mockImplementation((id, onEvent, options) => new Promise((resolve) => {
      streams.push({ onEvent, resolve })
      options.signal.addEventListener('abort', resolve)
    }))
    api.runEvents.mockResolvedValueOnce({ next: 1, events: [event(1)] })
      .mockRejectedValueOnce(new Error('offline'))
      .mockResolvedValue({ next: 3, events: [event(2), event(3)] })
    renderHook(() => useRunEvents('run-a', received))
    await act(async () => {})
    await act(async () => { streams[0].onEvent(event(3)); streams[0].resolve() })
    await act(async () => { await vi.advanceTimersByTimeAsync(3000) })
    expect(api.runEvents).toHaveBeenNthCalledWith(3, 'run-a', 1)
    expect(received.mock.calls.map(([ev]) => ev.seq)).toEqual([1, 3, 2])
  })
})

describe('run output isolation', () => {
  it('ignores an old run log response after selecting another operation', async () => {
    let resolveOld
    api.runLog.mockImplementationOnce(() => new Promise((resolve) => { resolveOld = resolve }))
      .mockResolvedValue({ offset: 10, text: 'new output', running: false, returncode: 0 })
    const { result, rerender } = renderHook(({ id }) => useRunLog(id), { initialProps: { id: 'old-run' } })
    rerender({ id: 'new-run' })
    await act(async () => {})
    expect(result.current.text).toBe('new output')
    await act(async () => { resolveOld({ offset: 10, text: 'old output', running: false, returncode: 1 }) })
    expect(result.current.text).toBe('new output')
    expect(result.current.returncode).toBe(0)
  })
})

describe('reusable diagnostic views', () => {
  it('renders flattened event error, state and command details', () => {
    const events = [event(1, { state: 'failed', error: 'engine refused' }), event(2, { cmd: ['python', 'verify.py'] })]
    const { unmount } = render(<EventList events={events} />)
    expect(screen.getByText('engine refused')).toBeTruthy()
    expect(screen.getByText('python verify.py')).toBeTruthy()
    unmount()
    render(<Timeline events={events} />)
    expect(screen.getByText('failed')).toBeTruthy()
    expect(screen.getByText('engine refused')).toBeTruthy()
    expect(screen.getByText('python verify.py')).toBeTruthy()
  })

  it('shows arbitrary evidence directories in range mode, with visible downloads', async () => {
    api.runArtifacts.mockResolvedValue([
      { path: 'engine-generated-name/REPORT.md', bytes: 100 },
      { path: 'collection.json', bytes: 200 },
    ])
    render(<Evidence runId="run-a" range={range} />)
    await screen.findByText('Range evidence')
    expect(screen.getByText('engine-generated-name · 1 files')).toBeTruthy()
    expect(screen.getByText('Workspace root · 1 files')).toBeTruthy()
    expect(screen.getByRole('button', { name: 'Download engine-generated-name/REPORT.md' }).className).not.toContain('opacity-0')
    expect(screen.queryByText(/No evidence directory named/)).toBeNull()
  })
})

describe('StageStrip: the wire decides, not the record string', () => {
  // (2026-11-06 audit) The chip sat at 1/8 · Cleanup for ~12 minutes while the driver
  // log said phases 2-3: the stale record `stage` outranked the stage events.
  it('follows the latest stage event when the record stage lags behind', () => {
    render(<StageStrip action="deploy" state="running" stage="phase 1/8 cleanup"
      stageEvents={[
        { seq: 1, kind: 'stage', stage: 'phase 1/8 cleanup', index: 1, total: 8, ts: 1800000000 },
        { seq: 2, kind: 'stage', stage: 'phase 2/8 engine_template', index: 2, total: 8, ts: 1800000060 },
        { seq: 3, kind: 'stage', stage: 'phase 3/8 repair_sweep', index: 3, total: 8, ts: 1800000120 },
      ]} />)
    expect(screen.getByText(/3\/8 · Repair sweep/i)).toBeTruthy()
    expect(screen.queryByText(/1\/8 · Cleanup/)).toBeNull()
  })

  it('still falls back to the record stage when no events have arrived', () => {
    render(<StageStrip action="deploy" state="running" stage="phase 5/8 firewall_bootstrap" stageEvents={[]} />)
    expect(screen.getByText(/5\/8 · Firewall bootstrap/i)).toBeTruthy()
  })

  it('ignores non-indexed events with an unknown name rather than resetting to todo', () => {
    // Older runner records stamped only names; an event the stage list cannot name must
    // not drop the chip below what the record already knows.
    render(<StageStrip action="deploy" state="running" stage="phase 4/8 golden_set"
      stageEvents={[{ seq: 9, kind: 'stage', stage: 'a driver note', ts: 1800000000 }]} />)
    expect(screen.getByText(/4\/8 · Golden set/i)).toBeTruthy()
  })
})

describe('RunError: a failure is evidence, not a footnote', () => {
  const long = 'nakon deploy reported success but nothing was applied: all 1 machine(s) ran zero steps (dc01-team120). rc=0 with no per-machine step results means the hosts never answered'

  it('labels the exception and keeps the message at reading size', () => {
    render(<RunError error={`RuntimeError: ${long}`} />)
    expect(screen.getByText('RuntimeError')).toBeTruthy()
    expect(screen.getByText(long).className).toContain('line-clamp-2')
  })

  it('reveals the full error in place, without leaving the row', () => {
    render(<RunError error={`RuntimeError: ${long}`} />)
    fireEvent.click(screen.getByRole('button', { name: 'Show full error' }))
    expect(screen.getByRole('button', { name: 'Show less' })).toBeTruthy()
    expect(screen.getByText(long).className).not.toContain('line-clamp-2')
  })

  it('expands without triggering the row that hosts it', () => {
    const pick = vi.fn()
    render(<div onClick={pick}><RunError error={`RuntimeError: ${long}`} /></div>)
    fireEvent.click(screen.getByRole('button', { name: 'Show full error' }))
    expect(screen.getByRole('button', { name: 'Show less' })).toBeTruthy()
    expect(pick).not.toHaveBeenCalled()
  })

  it('stays compact when the whole error already fits', () => {
    render(<RunError error="RuntimeError: vmid 4151: bootstrap script failed (rc=1): #< CLIXML" />)
    expect(screen.getByText(/bootstrap script failed/)).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Show full error' })).toBeNull()
  })

  it('does not invent an exception class for a bare message', () => {
    render(<RunError error="exit rc=None with no diagnostic line (see run.log)" />)
    expect(screen.getByText('Run failure')).toBeTruthy()
    expect(screen.getByText(/no diagnostic line/)).toBeTruthy()
  })
})
