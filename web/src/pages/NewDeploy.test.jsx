import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import NewDeploy from './NewDeploy'
import { ToastProvider } from '../components/kit'
import { api } from '../api'

vi.mock('../api', () => ({
  api: {
    comps: vi.fn(),
    comp: vi.fn(),
    nodes: vi.fn(),
    runs: vi.fn(),
    requests: vi.fn().mockResolvedValue([]),
    ranges: vi.fn().mockResolvedValue([]),
    submitRun: vi.fn(),
    putNodes: vi.fn(),
  },
  onTokenChanged: () => () => {},
}))

const cdeDetail = {
  id: 'cde-2026',
  name: 'CDE-2026',
  compfile: [
    ['name', 'CDE-2026'],
    ['remote_access', '0'],
    ['red.engine', 'tlaloc'],
  ],
  boxes: [
    { name: 'dc01', cpu: 2, memory_mb: 4096 },
    { name: 'web01', cpu: 1, memory_mb: 2048 },
  ],
}

beforeEach(() => {
  vi.clearAllMocks()
  api.comps.mockResolvedValue([{ id: 'cde-2026', name: 'CDE-2026' }])
  api.comp.mockResolvedValue(cdeDetail)
  api.nodes.mockResolvedValue({
    nodes: [
      { platform: 'proxmox', name: 'hdd-150', node: 'proxmox', datastore: 'hdd', has_token: true },
    ],
  })
  api.runs.mockResolvedValue([])
})
afterEach(cleanup)

function renderPage(initialEntry = '/deploy?comp=cde-2026') {
  return render(
    <MemoryRouter initialEntries={[initialEntry]}>
      <ToastProvider>
        <Routes>
          <Route path="/deploy" element={<NewDeploy />} />
          <Route path="/runs" element={<div>Runs page</div>} />
        </Routes>
      </ToastProvider>
    </MemoryRouter>,
  )
}

describe('NewDeploy page', () => {
  it('submits web portal, portal gate, network VPN, and auto-block overrides', async () => {
    api.submitRun.mockResolvedValue({ id: 'run-new-1', action: 'deploy', comp_id: 'cde-2026', state: 'queued' })
    renderPage()
    await screen.findByText(/2 boxes per team:/)

    // Enable student web portal + network access VPN via the two Enable buttons in section 2
    const enableBtns = screen.getAllByRole('button', { name: 'Enable' })
    await userEvent.click(enableBtns[0]) // Web portal
    await userEvent.click(enableBtns[1]) // Network VPN (index shifts after portal expands? wait - let's click portal gate too)
    // Open portal gate checkbox appears once web portal is enabled
    const openGate = await screen.findByRole('checkbox', { name: /Open console gate immediately/ })
    await userEvent.click(openGate)

    // Ensure VPN is enabled by clicking the Enable button inside the VPN card
    const vpnHeading = screen.getByText('Network access / VPN (Headscale)').closest('div').parentElement
    const vpnEnable = Array.from(vpnHeading.querySelectorAll('button')).find((b) => b.textContent === 'Enable')
    await userEvent.click(vpnEnable)

    await userEvent.click(screen.getByRole('button', { name: /Deploy 2 teams/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Deploy', selector: 'div[role="dialog"] button' }))

    await waitFor(() => expect(api.submitRun).toHaveBeenCalledTimes(1))
    const body = api.submitRun.mock.calls[0][0]
    expect(body.comp_id).toBe('cde-2026')
    expect(body.action).toBe('deploy')
    expect(body.params.auto_block).toBe(true)
    expect(body.params.portal_open).toBe(true)
    expect(body.params.compfile_overrides).toMatchObject({
      portal: '1',
      remote_access: '1',
    })
  })

  it('blocks deploy inline when Engine VM ID collides with derived team box VMIDs', async () => {
    renderPage()
    await screen.findByText(/2 boxes per team:/)
    fireEvent.change(screen.getByLabelText(/^Team identifiers/), { target: { value: '120,121' } })
    fireEvent.change(screen.getByLabelText(/^Engine VM ID/), { target: { value: '1410' } })
    expect(screen.getByRole('alert').textContent).toContain('1410')
    expect(screen.getByRole('button', { name: /Deploy 2 teams/ }).disabled).toBe(true)
  })
})
