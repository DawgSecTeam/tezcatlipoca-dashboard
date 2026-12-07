import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import Range from './Range'
import { ConfirmProvider } from '../components/kit'
import { api } from '../api'
import { useCompetitionData, useRangeData, useRangeDiagnosis } from '../useRangeData'
vi.mock('../api', () => ({ api: { submitRun: vi.fn(), studentPortal: vi.fn(), setStudentPortal: vi.fn(), run: vi.fn(), runEvents: vi.fn(), requests: vi.fn().mockResolvedValue([]), ranges: vi.fn().mockResolvedValue([]) }, onTokenChanged: () => () => {} }))
vi.mock('../useRangeData', () => ({ useRangeData: vi.fn(), useCompetitionData: vi.fn(), useRangeDiagnosis: vi.fn() }))
vi.mock('../components/RunTeams', () => ({ default: () => <div>Team inventory</div>, ResetRequests: () => <section><h3>Reset requests</h3></section> }))
vi.mock('../components/RunInfra', () => ({ default: () => <div>Technical inventory</div> }))
vi.mock('../components/runui', () => ({ ACTION_LABEL: {}, ResetBoxModal: () => null, StageRail: () => null, StageStrip: () => null, StatePill: ({ state }) => <span>{state}</span>, stagesFor: (a) => (a === 'deploy' ? ['a', 'b'] : ['a']), useRunActions: () => ({}), useRunEvents: () => ({ live: false }), useRunLog: () => ({}), LogTail: () => null }))
vi.mock('./Run', () => ({ default: () => null, Evidence: () => <div>Range evidence</div>, Output: () => <div>Raw output viewer</div>, Timeline: () => null }))

const fixture = {
  id: 'range-one', key: '/synthetic/one/comp', name: 'One competition', comp_id: 'one', state: 'live', live: true,
  deploy_run_id: 'deploy-one', engine_ref: 'origin-ref', has_recorded_vms: true,
  requests: [{ status: 'pending' }],
  runs: [{ id: 'old-reset', action: 'redeploy', state: 'succeeded', engine_ref: 'other-ref', params: { comp_dir: '/synthetic/other/comp' } }, { id: 'deploy-one', action: 'deploy', state: 'succeeded', engine_ref: 'origin-ref' }],
  inventory: { counts: { teams: 1, boxes: 3 }, teams: [{ key: 'team1', subnet: '10.1.0.0/24', boxes: [{}, {}, {}] }], deploy: { degradations: ['web01 lagged'] } },
}
function open(path = '/ranges/range-one') {
  return render(<ConfirmProvider><MemoryRouter initialEntries={[path]}><Routes><Route path="/ranges/:rangeId/*" element={<Range />} /></Routes></MemoryRouter></ConfirmProvider>)
}
afterEach(cleanup)
beforeEach(() => {
  vi.clearAllMocks()
  useRangeData.mockReturnValue({ data: fixture, error: null, updated: Date.now(), refresh: vi.fn() })
  useCompetitionData.mockReturnValue({ view: { state: 'ready', links: { scoreboard: 'http://192.0.2.10' }, creds: { admin: { user: 'admin', password: 'ADMIN-SECRET' } } }, error: null })
  useRangeDiagnosis.mockReturnValue(null)
  api.studentPortal.mockResolvedValue({ available: true, published: false })
  api.runEvents.mockResolvedValue({ events: [] })
  api.run.mockResolvedValue({})
  api.submitRun.mockResolvedValue({ id: 'verify-new', action: 'verify' })
})

it('puts scoring state, controls, tools and credentials in the command bar, then attention and teams', async () => {
  open()
  expect(screen.getByRole('region', { name: 'Scoring' })).toBeTruthy()
  expect(screen.getByRole('region', { name: 'Tools and credentials' })).toBeTruthy()
  expect(screen.getByText('Ready to start')).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Start the competition' })).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Scoreboard ↗' }).getAttribute('href')).toBe('http://192.0.2.10')
  await userEvent.click(screen.getByRole('button', { name: 'Reveal admin password' }))
  expect(screen.getByText('ADMIN-SECRET')).toBeTruthy()
  const headings = screen.getAllByRole('heading').map((element) => element.textContent)
  expect(headings.indexOf('Attention needed')).toBeLessThan(headings.indexOf('Reset requests'))
  expect(headings.indexOf('Reset requests')).toBeLessThan(headings.findIndex((h) => h.startsWith('Teams')))
  expect(headings).toEqual(expect.arrayContaining(['Range', 'Recent activity']))
  expect(screen.getByText('1 pending')).toBeTruthy()
  expect(screen.queryByText('Raw output viewer')).toBeNull()
})

it('publishes and unpublishes the selected range', async () => {
  api.setStudentPortal.mockResolvedValueOnce({ available: true, published: true, url: 'https://student.example/event/one/' })
    .mockResolvedValueOnce({ available: true, published: false })
  open()
  const button = screen.getByRole('switch', { name: 'Public student portal' })
  await waitFor(() => expect(button.disabled).toBe(false))
  await userEvent.click(button)
  expect(api.setStudentPortal).toHaveBeenCalledWith('range-one', true)
  expect(button.getAttribute('aria-checked')).toBe('true')
  expect(screen.getByRole('link', { name: 'Open student portal ↗' }).getAttribute('href'))
    .toBe('https://student.example/event/one/')
  await userEvent.click(button)
  expect(api.setStudentPortal).toHaveBeenCalledWith('range-one', false)
  expect(button.getAttribute('aria-checked')).toBe('false')
})

it('renders the engine round record as its round number', () => {
  useCompetitionData.mockReturnValue({ view: { state: 'running', engine: { last_round: { ID: 3, StartTime: '2026-10-18T00:00:00Z', Checks: null, SLAs: null } } }, error: null })
  open()
  expect(screen.getByText(/round 3/)).toBeTruthy()
})

it('does not offer dead engine links while the engine is not answering', () => {
  useCompetitionData.mockReturnValue({
    view: {
      state: 'unknown', reachable: false, links: { scoreboard: 'http://dead', portal: 'http://portal' },
      creds: { admin: { user: 'admin', password: 'ADMIN-SECRET' } },
    }, error: null,
  })
  open()
  expect(screen.queryByRole('link', { name: 'Scoreboard ↗' })).toBeNull()
  expect(screen.getByRole('link', { name: 'Team portal ↗' })).toBeTruthy()
  expect(screen.getByText(/its admin links open once it does/)).toBeTruthy()
})

it('does not offer recorded passwords for a range with no infrastructure', () => {
  useRangeData.mockReturnValue({
    data: { ...fixture, has_recorded_vms: false },
    error: null, refresh: vi.fn(),
  })
  useCompetitionData.mockReturnValue({
    view: { state: 'unknown', reachable: false, links: {}, creds: { admin: { user: 'admin', password: 'ADMIN-SECRET' } } },
    error: null,
  })
  open()
  expect(screen.getByText('No engine recorded')).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'Copy admin password' })).toBeNull()
})

it('surfaces an in-flight operation with its controls on the overview', () => {
  useRangeData.mockReturnValue({ data: { ...fixture, state: 'building', runs: [{ id: 'deploy-one', action: 'deploy', state: 'paused', stage: 'phase 4/8' }] }, error: null, refresh: vi.fn() })
  open()
  expect(screen.getByRole('heading', { name: 'deploy in progress' })).toBeTruthy()
  expect(screen.getAllByRole('link', { name: 'View output' }).some((link) => link.getAttribute('href').endsWith('operation=deploy-one'))).toBe(true)
})

it('does not offer competition controls until the deploy that builds the engine finishes', () => {
  // The engine can answer /api/engine mid-build, so a "ready" view arrives while the deploy
  // is still running. Nothing in the competition bar is usable then — least of all Start.
  useRangeData.mockReturnValue({ data: { ...fixture, state: 'building', runs: [{ id: 'deploy-one', action: 'deploy', state: 'running', stage: 'phase 5/8' }] }, error: null, refresh: vi.fn() })
  useCompetitionData.mockReturnValue({
    view: { state: 'ready', deploying: true, links: { scoreboard: 'http://192.0.2.10' }, creds: { admin: { user: 'admin', password: 'ADMIN-SECRET' } } },
    error: null,
  })
  open()
  expect(screen.queryByRole('button', { name: 'Start the competition' })).toBeNull()
  expect(screen.queryByRole('region', { name: 'Tools and credentials' })).toBeNull()
  expect(screen.queryByText('ADMIN-SECRET')).toBeNull()
  expect(screen.queryByRole('link', { name: 'Scoreboard ↗' })).toBeNull()
})

it('withholds range actions while the range is being torn down', () => {
  useRangeData.mockReturnValue({
    data: { ...fixture, state: 'building', runs: [{ id: 'down-one', action: 'destroy', state: 'running' }] },
    error: null, refresh: vi.fn(),
  })
  useCompetitionData.mockReturnValue({ view: { state: 'ready', links: {}, creds: {} }, error: null })
  open()
  expect(screen.queryByRole('button', { name: 'Start the competition' })).toBeNull()
  expect(screen.getByRole('button', { name: 'Verify range' }).disabled).toBe(true)
  expect(screen.getByRole('button', { name: 'Reset a box' }).disabled).toBe(true)
})

it('does not offer competition controls while a verify or box reset is in flight', () => {
  for (const action of ['verify', 'redeploy']) {
    useRangeData.mockReturnValue({
      data: { ...fixture, state: 'building', runs: [{ id: 'op-one', action, state: 'running' }] },
      error: null, refresh: vi.fn(),
    })
    useCompetitionData.mockReturnValue({ view: { state: 'ready', links: {}, creds: {} }, error: null })
    const view = open()
    expect(screen.queryByRole('button', { name: 'Start the competition' })).toBeNull()
    expect(screen.queryByRole('region', { name: 'Tools and credentials' })).toBeNull()
    expect(screen.getByRole('button', { name: 'Verify range' }).disabled).toBe(true)
    view.unmount()
  }
})

it('withholds the competition bar while a lifecycle action is still running', () => {
  useRangeData.mockReturnValue({
    data: { ...fixture, state: 'building', runs: [{ id: 'start-one', action: 'start', state: 'running' }] },
    error: null, refresh: vi.fn(),
  })
  useCompetitionData.mockReturnValue({ view: { state: 'ready', links: { scoreboard: 'http://192.0.2.10' }, creds: {} }, error: null })
  open()
  expect(screen.queryByRole('button', { name: 'Start the competition' })).toBeNull()
  expect(screen.queryByRole('region', { name: 'Tools and credentials' })).toBeNull()
})

it('keeps controls tied to range origin even when an old operation is selected', async () => {
  open('/ranges/range-one/activity?operation=old-reset')
  await userEvent.click(screen.getByRole('button', { name: 'Verify range' }))
  await waitFor(() => expect(api.submitRun).toHaveBeenCalledWith({ comp_id: 'one', engine_ref: 'origin-ref', action: 'verify', params: { comp_dir: '/synthetic/one/comp' } }))
  expect(screen.getByText('verify-new')).toBeTruthy()
  expect(screen.getByRole('link', { name: 'View operation' }).getAttribute('href')).toContain('operation=verify-new')
})

it('does not offer enabled range controls for retired ranges', () => {
  useRangeData.mockReturnValue({ data: { ...fixture, state: 'retired' }, error: null, refresh: vi.fn() })
  open()
  expect(screen.getByRole('button', { name: 'Verify range' }).disabled).toBe(true)
  expect(screen.getByRole('button', { name: 'Reset a box' }).disabled).toBe(true)
  expect(screen.queryByRole('button', { name: 'More range actions' })).toBeNull()
  expect(screen.getByText(/Competition archived/)).toBeTruthy()
})

it('offers teardown-only on a retired range that still records kept templates', async () => {
  useRangeData.mockReturnValue({
    data: {
      ...fixture, state: 'retired', live: false, has_recorded_vms: false,
      reclaimable_templates: true,
      kept_templates: [{ kind: 'engine_template', vmid: 3140 }, { kind: 'golden', vmid: 3150 }],
    }, error: null, refresh: vi.fn(),
  })
  open()
  expect(screen.getByText(/still records this competition's kept templates/)).toBeTruthy()
  expect(screen.getByText(/3140, 3150/)).toBeTruthy()
  expect(screen.getByRole('button', { name: 'Verify range' }).disabled).toBe(true)
  expect(screen.getByRole('button', { name: 'Reset a box' }).disabled).toBe(true)
  await userEvent.click(screen.getByRole('button', { name: 'More range actions' }))
  await userEvent.click(screen.getByRole('button', { name: /Destroy this range/ }))
  await userEvent.click(screen.getByRole('button', { name: 'Destroy this range' }))
  await waitFor(() => expect(api.submitRun).toHaveBeenCalledWith({
    comp_id: 'one', action: 'destroy',
    params: { comp_dir: '/synthetic/one/comp' },
  }))
})

it('does not call a range with no infrastructure engine-unreachable', () => {
  useRangeData.mockReturnValue({
    data: { ...fixture, state: 'teardown_failed', has_recorded_vms: false, inventory: { ...fixture.inventory, counts: { teams: 1, boxes: 0 }, teams: [] } },
    error: null, refresh: vi.fn(),
  })
  useCompetitionData.mockReturnValue({ view: { state: 'unknown', reachable: false, links: {}, creds: {} }, error: null })
  open()
  expect(screen.getByText('No engine recorded')).toBeTruthy()
  expect(screen.queryByText('Engine unreachable')).toBeNull()
  expect(screen.getAllByText(/records no infrastructure/).length).toBeGreaterThan(0)
  expect(screen.queryByRole('button', { name: 'Start the competition' })).toBeNull()
})

it('shows the selected operation failure from the run detail endpoint', async () => {
  useRangeData.mockReturnValue({
    data: { ...fixture, runs: [{ id: 'bad-run', action: 'scrim', state: 'failed', created_at: Date.now() / 1000 }] },
    error: null, refresh: vi.fn(),
  })
  api.run.mockResolvedValue({ id: 'bad-run', error: 'RuntimeError: compose up failed' })
  open('/ranges/range-one/activity?operation=bad-run')
  expect(await screen.findByText(/RuntimeError: compose up failed/)).toBeTruthy()
})

it('closes the range actions menu on Escape instead of leaving it over the page', async () => {
  open()
  await userEvent.click(screen.getByRole('button', { name: 'More range actions' }))
  expect(screen.getByRole('button', { name: /Destroy this range/ })).toBeTruthy()
  await userEvent.keyboard('{Escape}')
  await waitFor(() => expect(screen.queryByRole('button', { name: /Destroy this range/ })).toBeNull())
})

it('leads with the server diagnosis when the range has a real problem', () => {
  useRangeDiagnosis.mockReturnValue({
    subject: { kind: 'range', id: 'range-one', comp_id: 'one', state: 'failed' },
    severity: 'error',
    headline: 'one range failed to deploy: A Python dependency is missing in the service venv',
    findings: [{
      code: 'missing_dependency', severity: 'error',
      title: 'A Python dependency is missing in the service venv',
      detail: 'The drivers run under the service interpreter.',
      advice: 'Install requirements.txt in that venv, then submit again.',
      evidence: [{ source: 'run-log', line: 9, offset: 0, quote: "ModuleNotFoundError: No module named 'toml'" }],
    }],
    facts: { returncode: 1, duration_s: 30 },
    as_of: Date.now() / 1000,
  })
  open()
  expect(screen.getByText(/failed to deploy/)).toBeTruthy()
  expect(screen.getByText(/No module named 'toml'/)).toBeTruthy()
  expect(screen.queryByRole('region', { name: 'Attention needed' })).toBeNull()
})

it('holds Verify and Reset back until the deploy reached phase 4', () => {
  // (2026-11-06 audit) A deploy that died at phase 2 has no boxes: both offered actions
  // produced strings of meaningless check failures instead.
  useRangeData.mockReturnValue({
    data: { ...fixture, state: 'failed', deploy_failed: true, deploy_phase: 2 },
    error: null, refresh: vi.fn(),
  })
  open()
  const verify = screen.getByRole('button', { name: /Verify range/ })
  expect(verify.disabled).toBe(true)
  expect(verify.getAttribute('title')).toMatch(/never reached phase 4 .*stopped at phase 2/)
  expect(screen.getByRole('button', { name: /Reset a box/ }).disabled).toBe(true)
})

it('lets Verify and Reset through once the deploy is recorded at phase 4 or beyond', () => {
  useRangeData.mockReturnValue({
    data: { ...fixture, state: 'failed', deploy_failed: true, deploy_phase: 4 },
    error: null, refresh: vi.fn(),
  })
  open()
  expect(screen.getByRole('button', { name: /Verify range/ }).disabled).toBe(false)
})

it('names the reclaim for a failed deploy that still holds its VMs', () => {
  // The poisoned case: leftovers collide with every later preflight, so the destroy
  // becomes a named header button and an overview banner, not an item behind the ⋯ menu.
  useRangeData.mockReturnValue({
    data: { ...fixture, state: 'failed', deploy_failed: true, deploy_phase: 3, has_recorded_vms: true },
    error: null, refresh: vi.fn(),
  })
  open()
  expect(screen.getByRole('button', { name: /Destroy leftover VMs/ })).toBeTruthy()
  expect(screen.queryByRole('button', { name: 'More range actions' })).toBeNull()
  expect(screen.getByText(/still holds its VMs and bridge/)).toBeTruthy()
  // And the command bar tells the truth about which step failed (not 'retry the teardown').
  expect(screen.getByText(/last deploy did not finish, and this range still holds/)).toBeTruthy()
})
