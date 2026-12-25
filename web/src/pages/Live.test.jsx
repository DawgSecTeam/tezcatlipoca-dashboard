import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import Live from './Live'
import { api } from '../api'
vi.mock('../api', () => ({ api: { rangeBoard: vi.fn(), runs: vi.fn().mockResolvedValue([]), comps: vi.fn(), requests: vi.fn().mockResolvedValue([]), ranges: vi.fn().mockResolvedValue([]) }, onTokenChanged: () => () => {} }))
vi.mock('../components/runui', () => ({ ACTION_LABEL: { verify: 'Verify', deploy: 'Deploy' }, NewRunModal: () => null, stageProgress: (run) => ({ total: 1, idx: 0, label: run.stage || '' }) }))
afterEach(cleanup)

it('leads each card with its status: requests, live operation progress, then scoring', async () => {
  api.comps.mockResolvedValue([])
  api.rangeBoard.mockResolvedValue([
    { id: 'range-a', deploy_run_id: 'deploy-one', comp_id: 'same', name: 'Shared competition', live: true, state: 'live', has_recorded_vms: true, counts: { teams: 1, boxes: 3 }, nodes: ['node-a'], active_runs: [], pending_requests: 1, deployed_at: Date.now() / 1000 - 7200, links: { scoreboard: 'http://192.0.2.10' }, latest_run: { id: 'verify-one', action: 'verify', state: 'succeeded' } },
    { id: 'range-b', deploy_run_id: 'deploy-two', comp_id: 'same', name: 'Shared competition', live: true, state: 'building', has_recorded_vms: true, counts: { teams: 2, boxes: 6 }, nodes: ['node-b'], active_runs: [{ id: 'verify-two', action: 'verify', state: 'running', stage: 'Check services' }], deployed_at: Date.now() / 1000 - 120 },
    { id: 'range-c', deploy_run_id: 'deploy-three', comp_id: 'other', name: 'Drill', live: true, state: 'live', has_recorded_vms: true, counts: { teams: 4, boxes: 12 }, nodes: [], active_runs: [], scoring: { state: 'running', round: 12, reachable: true }, latest_run: { id: 'deploy-three', action: 'deploy', state: 'succeeded' } },
  ])
  render(<MemoryRouter><Live /></MemoryRouter>)
  const requests = await screen.findByRole('link', { name: '1 reset request pending' })
  expect(requests.getAttribute('href')).toBe('/ranges/range-a/teams')
  expect(screen.getByRole('link', { name: /^Verifying/ }).getAttribute('href')).toBe('/ranges/range-b/activity?operation=verify-two')
  expect(screen.getByText('Check services')).toBeTruthy()
  expect(screen.getByText('Scoring · round 12')).toBeTruthy()
  expect(screen.getByText('deployed 2h ago')).toBeTruthy()
  expect(screen.getByText(/^deploy started/)).toBeTruthy()
  expect(screen.getAllByRole('link', { name: /Open range/ }).map((link) => link.getAttribute('href'))).toContain('/ranges/range-b')
  expect(screen.queryByRole('link', { name: /Scoreboard/ })).toBeNull()
  expect(screen.getByRole('button', { name: 'Needs attention' }).textContent).toContain('1')
  await userEvent.click(screen.getByRole('button', { name: 'Operating' }))
  await waitFor(() => expect(screen.queryByRole('link', { name: '1 reset request pending' })).toBeNull())
  expect(screen.getByRole('link', { name: /^Verifying/ })).toBeTruthy()
})

it('identifies each range and links no engine that is not there', async () => {
  api.comps.mockResolvedValue([])
  api.rangeBoard.mockResolvedValue([
    { id: 'range-x', key: '/w/x', deploy_run_id: 'deploy-x', comp_id: 'same', name: 'Shared competition', live: true, state: 'teardown_failed', has_recorded_vms: false, counts: { teams: 2, boxes: 0 }, nodes: [], engine_ip: '192.0.2.37', active_runs: [], links: {}, deployed_at: Date.now() / 1000 - 300, latest_destroy: { id: 'down-x', action: 'destroy', state: 'failed', returncode: 1 }, latest_run: { id: 'down-x', action: 'destroy', state: 'failed' } },
    { id: 'range-y', deploy_run_id: 'deploy-y', comp_id: 'same2', name: 'Dark range', live: true, state: 'live', has_recorded_vms: true, counts: { teams: 1, boxes: 2 }, nodes: [], active_runs: [], scoring: { state: 'unknown', round: 0, reachable: false }, latest_run: { id: 'deploy-y', action: 'deploy', state: 'succeeded' } },
  ])
  render(<MemoryRouter><Live /></MemoryRouter>)
  expect(await screen.findByText('deploy-x')).toBeTruthy()
  expect(screen.getByText('192.0.2.37')).toBeTruthy()
  expect(screen.getByRole('link', { name: 'Teardown incomplete' }).getAttribute('href')).toBe('/ranges/range-x/activity?operation=down-x')
  expect(screen.getByRole('link', { name: 'Engine unreachable' }).getAttribute('href')).toBe('/ranges/range-y')
  expect(screen.queryByRole('link', { name: /Scoreboard/ })).toBeNull()
})

it('reconciles a board run the queue already reports as finished', async () => {
  api.comps.mockResolvedValue([])
  api.rangeBoard.mockResolvedValue([
    { id: 'range-z', deploy_run_id: 'deploy-z', comp_id: 'z', name: 'Zed', live: true, state: 'building', has_recorded_vms: true, counts: { teams: 2, boxes: 6 }, nodes: [], active_runs: [{ id: 'deploy-z', action: 'deploy', state: 'running', stage: 'phase 1/8 cleanup' }], deployed_at: Date.now() / 1000 - 60 },
  ])
  api.runs.mockResolvedValue([{ id: 'deploy-z', action: 'deploy', state: 'succeeded', returncode: 0 }])
  render(<MemoryRouter><Live /></MemoryRouter>)
  expect(await screen.findByText('Deployed')).toBeTruthy()
  expect(screen.queryByRole('link', { name: /^Deploying/ })).toBeNull()
})

it('keeps the board row when the queue fetch itself failed', async () => {
  api.comps.mockResolvedValue([])
  api.rangeBoard.mockResolvedValue([
    { id: 'range-q', deploy_run_id: 'deploy-q', comp_id: 'q', name: 'Queued loss', live: true, state: 'building', has_recorded_vms: true, counts: {}, nodes: [], active_runs: [{ id: 'deploy-q', action: 'deploy', state: 'running', stage: 'phase 2/8 engine_template' }], deployed_at: Date.now() / 1000 - 60 },
  ])
  api.runs.mockRejectedValue(new Error('offline'))
  render(<MemoryRouter><Live /></MemoryRouter>)
  expect(await screen.findByRole('link', { name: /^Deploying/ })).toBeTruthy()
})

it('warns prominently when cloud resources remain up', async () => {
  api.comps.mockResolvedValue([])
  api.rangeBoard.mockResolvedValue([
    { id: 'range-g', comp_id: 'gcp-acc', name: 'GCP acceptance', live: true, state: 'live', platform: 'gcp', has_recorded_vms: true, counts: {}, nodes: [], active_runs: [], deployed_at: Date.now() / 1000 - 86400 * 3 },
    { id: 'range-p', comp_id: 'pve', name: 'PVE range', live: true, state: 'teardown_failed', platform: 'proxmox', has_recorded_vms: true, counts: {}, nodes: [], active_runs: [], deployed_at: Date.now() / 1000 - 60 },
    { id: 'range-r', comp_id: 'old', name: 'Retired range', live: false, state: 'retired', platform: 'gcp', has_recorded_vms: false, counts: {}, nodes: [], active_runs: [] },
  ])
  render(<MemoryRouter><Live /></MemoryRouter>)
  const alert = await screen.findByRole('alert')
  expect(alert.textContent).toContain('Cloud resources remain up — 2 ranges are standing')
  expect(alert.textContent).toContain('cloud charges every day it stands')
  const links = screen.getAllByRole('link', { name: /tear down/ })
  expect(links.map((link) => link.getAttribute('href'))).toEqual(['/ranges/range-g', '/ranges/range-p'])
  expect(alert.textContent).not.toContain('Retired range')
})

it('shows no standing-resources warning when the board is clear', async () => {
  api.comps.mockResolvedValue([])
  api.rangeBoard.mockResolvedValue([
    { id: 'range-r', comp_id: 'old', name: 'Retired range', live: false, state: 'retired', platform: 'gcp', has_recorded_vms: false, counts: {}, nodes: [], active_runs: [] },
  ])
  render(<MemoryRouter><Live /></MemoryRouter>)
  await screen.findByText('Retired ranges')
  expect(screen.queryByText(/Cloud resources remain up/)).toBeNull()
})
