import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api } from '../api'
import TopNav from '../components/Nav'
import { derivedBoxVmids, engineVmidConflict } from '../components/DeployPanel'
import { Button, Card, ErrorBanner, Field, Modal, inputCls } from '../components/ui'
import { Icon, PageHeader, Stepper, agoMs, fmtMem, useToast } from '../components/kit'
import { ACTION_LABEL } from '../components/runui'

const INITIAL_FORM = {
  comp_id: '',
  teams: 2,
  platform: 'proxmox',
  nodes: [],
  engine_node: '',
  team_node: '',
  auto_block: true,
  team_identifiers: '',
  scoring_vmid: '',
  engine_mgmt_ip: '',
  thin_headroom: '',
  // Student dashboards & network access ('default' | '1' | '0')
  portal: 'default',
  portal_open: false,
  portal_firewall_console: 'default',
  portal_scoreboard_url: '',
  remote_access: 'default',
  // Lifecycle & red team
  start_after_deploy: false,
  red_c2: 'default',
  red_assume_breach: 'default',
  red_c2_engine: 'default',
  red01_vmid: '',
  red01_ip: '',
  // Build & advanced
  engine_ref: '',
  replant_goldens: false,
  apt_cache: 'default',
  nakon_jobs: '',
  from_phase: '',
  force_from_phase: false,
}

function TriToggle({ value, onChange, defaultLabel, labels = ['Enable', 'Disable'], values = ['1', '0'] }) {
  const opts = [
    ['default', defaultLabel],
    [values[0], labels[0]],
    [values[1], labels[1]],
  ]
  return (
    <div className="inline-flex rounded-lg border border-line bg-sunken/60 p-0.5">
      {opts.map(([v, label]) => (
        <button
          key={v}
          type="button"
          onClick={() => onChange(v)}
          aria-pressed={value === v}
          className={`rounded-md px-2.5 py-1 text-xs font-semibold transition ${
            value === v ? 'bg-surface text-fg shadow-sm' : 'text-muted hover:text-fg'
          }`}>
          {label}
        </button>
      ))}
    </div>
  )
}

function SectionHeading({ title, sub }) {
  return (
    <div className="mb-4">
      <h2 className="text-sm font-semibold text-fg">{title}</h2>
      {sub && <p className="mt-0.5 text-xs text-faint">{sub}</p>}
    </div>
  )
}

function compfileMap(detail) {
  return Object.fromEntries(detail?.compfile || [])
}

function flagDefault(cf, key, fallback) {
  if (cf[key] === undefined) return fallback
  const v = String(cf[key]).trim().toLowerCase()
  return v !== '0' && v !== 'false' && v !== 'off' && v !== 'no'
}

export function buildDeployPayload(form, isGcp) {
  const teams = Number(form.teams) || 0
  const compfile_overrides = {}
  if (form.portal !== 'default') compfile_overrides.portal = form.portal
  if (form.portal_firewall_console !== 'default') compfile_overrides.portal_firewall_console = form.portal_firewall_console
  if (form.portal_scoreboard_url.trim()) compfile_overrides.portal_scoreboard_url = form.portal_scoreboard_url.trim()
  if (form.remote_access !== 'default') compfile_overrides.remote_access = form.remote_access
  if (form.red_c2 !== 'default') compfile_overrides['red.c2'] = form.red_c2
  if (form.red_assume_breach !== 'default') compfile_overrides['red.assume_breach'] = form.red_assume_breach
  if (form.red_c2_engine !== 'default') compfile_overrides['red.c2_engine'] = form.red_c2_engine
  if (!isGcp && form.red01_vmid.trim()) compfile_overrides.red01_vmid = form.red01_vmid.trim()
  if (!isGcp && form.red01_ip.trim()) compfile_overrides.red01_ip = form.red01_ip.trim()
  if (form.apt_cache !== 'default') compfile_overrides.apt_cache = form.apt_cache
  if (form.nakon_jobs.trim()) compfile_overrides.nakon_jobs = form.nakon_jobs.trim()

  const params = {}
  if (form.start_after_deploy) params.start_after_deploy = true
  if (!isGcp && form.auto_block && !form.team_identifiers.trim()) params.auto_block = true
  if (form.replant_goldens) params.replant_goldens = true
  if (form.from_phase.trim()) {
    params.from_phase = Number(form.from_phase)
    if (form.force_from_phase) params.force_from_phase = true
  }
  if (form.portal_open) params.portal_open = true
  if (!isGcp && form.thin_headroom.trim()) params.thin_headroom = form.thin_headroom.trim()
  if (Object.keys(compfile_overrides).length) params.compfile_overrides = compfile_overrides

  return {
    comp_id: form.comp_id,
    engine_ref: form.engine_ref.trim(),
    teams,
    platform: form.platform,
    scoring_vmid: isGcp || !form.scoring_vmid ? null : Number(form.scoring_vmid),
    engine_node: isGcp ? '' : form.engine_node,
    team_node: isGcp ? '' : form.team_node.trim(),
    nodes: isGcp ? [] : form.nodes,
    team_identifiers: form.team_identifiers.trim() || null,
    engine_mgmt_ip: isGcp ? null : (form.engine_mgmt_ip.trim() || null),
    ...(Object.keys(params).length ? { params } : {}),
  }
}

export default function NewDeploy() {
  const [searchParams] = useSearchParams()
  const navigate = useNavigate()
  const toast = useToast()
  const initialComp = searchParams.get('comp') || ''

  const [comps, setComps] = useState([])
  const [nodesData, setNodesData] = useState(null)
  const [form, setForm] = useState({ ...INITIAL_FORM, comp_id: initialComp })
  const [detail, setDetail] = useState(null)
  const [activeRuns, setActiveRuns] = useState([])
  const [err, setErr] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const [confirm, setConfirm] = useState(false)
  const [editingTargets, setEditingTargets] = useState(false)
  const [draft, setDraft] = useState([])
  const busy = useRef(false)

  useEffect(() => { document.title = 'New deploy · tezcatlipoca' }, [])

  useEffect(() => {
    api.comps().then((list) => setComps(list || [])).catch((e) => setErr(e))
    api.nodes().then((c) => {
      setNodesData(c)
      const all = c?.nodes || []
      const prox = all.filter((n) => (n.platform || 'proxmox') === 'proxmox')
      const gcp = all.find((n) => n.platform === 'gcp')
      setForm((f) => ({
        ...f,
        nodes: prox.map((n) => n.name),
        platform: prox.length || !gcp ? 'proxmox' : 'gcp',
      }))
    }).catch(() => {})
  }, [])

  useEffect(() => {
    if (!form.comp_id) { setDetail(null); setActiveRuns([]); return }
    let active = true
    api.comp(form.comp_id)
      .then((c) => { if (active) setDetail(c) })
      .catch(() => { if (active) setDetail(null) })
    const loadRuns = () => api.runs().then((rows) => {
      if (!active) return
      setActiveRuns((rows || []).filter((r) => r.comp_id === form.comp_id
        && ['queued', 'running', 'pausing', 'paused'].includes(r.state)))
    }).catch(() => {})
    loadRuns()
    const timer = setInterval(loadRuns, 15000)
    return () => { active = false; clearInterval(timer) }
  }, [form.comp_id])

  const allNodes = nodesData?.nodes || []
  const proxmoxNodes = allNodes.filter((n) => (n.platform || 'proxmox') === 'proxmox')
  const gcpTarget = allNodes.find((n) => n.platform === 'gcp')
  const isGcp = form.platform === 'gcp'
  const selectedNodes = proxmoxNodes.filter((n) => form.nodes.includes(n.name))

  const boxes = detail?.boxes || []
  const cf = useMemo(() => compfileMap(detail), [detail])
  const teams = Number(form.teams) || 0
  const sum = (k) => boxes.reduce((total, b) => total + (Number(b[k]) || 0), 0)

  const defaultPortal = flagDefault(cf, 'portal', false)
  const defaultRemoteAccess = flagDefault(cf, 'remote_access', true)
  const defaultAptCache = flagDefault(cf, 'apt_cache', true)
  const defaultFwConsole = flagDefault(cf, 'portal_firewall_console', true)
  const effectivePortal = form.portal === 'default' ? defaultPortal : form.portal === '1'
  const effectiveRemoteAccess = form.remote_access === 'default' ? defaultRemoteAccess : form.remote_access === '1'

  const boxVmids = derivedBoxVmids(form.team_identifiers, form.teams, boxes.length)
  const vmidConflict = !isGcp ? engineVmidConflict(form.team_identifiers, form.teams, boxes.length, form.scoring_vmid) : null
  const conflictCopy = vmidConflict
    ? `VMID ${vmidConflict.vmid} collides with this deploy's own boxes: team ${vmidConflict.identifier} `
      + `box ${vmidConflict.boxIndex + 1}${boxes[vmidConflict.boxIndex]?.name ? ` (${boxes[vmidConflict.boxIndex].name})` : ''} `
      + `lands on ${vmidConflict.vmid} (200 + ${vmidConflict.identifier}×10 + ${vmidConflict.boxIndex}).`
    : null

  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }))
  const toggleNode = (name) => setForm((f) => ({
    ...f,
    nodes: f.nodes.includes(name) ? f.nodes.filter((x) => x !== name) : [...f.nodes, name],
    engine_node: f.engine_node === name && f.nodes.includes(name) ? '' : f.engine_node,
  }))

  const setRow = (i, key) => (e) => setDraft((rows) => rows.map((r, j) => (j === i ? { ...r, [key]: e.target.value } : r)))
  const saveCatalog = async () => {
    setErr(null)
    try {
      const saved = await api.putNodes({ nodes: draft, balancing: nodesData?.balancing || {} })
      setNodesData(saved)
      setForm((f) => ({
        ...f,
        nodes: (saved.nodes || []).filter((n) => (n.platform || 'proxmox') === 'proxmox').map((n) => n.name),
      }))
      setEditingTargets(false)
    } catch (e) { setErr(e) }
  }

  const payload = useMemo(() => buildDeployPayload(form, isGcp), [form, isGcp])
  const overrides = payload.params?.compfile_overrides || {}

  const cliPreview = useMemo(() => {
    const parts = [
      'create-competition.py',
      '--competition', form.comp_id || '<comp>',
      '--teams', String(teams),
      '--yes',
    ]
    if (isGcp) parts.push('--platform', 'gcp')
    if (!isGcp && selectedNodes.length) parts.push('--nodes', 'nodes.json')
    if (!isGcp && form.engine_node) parts.push('--engine-node', form.engine_node)
    if (!isGcp && form.team_node.trim()) parts.push('--team-node', form.team_node.trim())
    if (!isGcp && form.scoring_vmid) parts.push('--scoring-vmid', form.scoring_vmid)
    if (form.team_identifiers.trim()) parts.push('--team-identifiers', form.team_identifiers.trim())
    else if (!isGcp && form.auto_block) parts.push('--auto-block')
    if (!isGcp && form.engine_mgmt_ip.trim()) parts.push('--engine-mgmt-ip', form.engine_mgmt_ip.trim())
    if (form.replant_goldens) parts.push('--replant-goldens')
    if (form.from_phase.trim()) {
      parts.push('--from-phase', form.from_phase.trim())
      if (form.force_from_phase) parts.push('--force-from-phase')
    }
    if (!form.start_after_deploy) parts.push('--hold-start')
    return parts.join(' ')
  }, [form, isGcp, selectedNodes.length, teams])

  const noBoxes = !!detail && boxes.length === 0
  const noTarget = isGcp && !gcpTarget?.has_credentials
  const canSubmit = !!form.comp_id && !noBoxes && !noTarget && !submitting && !vmidConflict

  const submit = async (action) => {
    if (busy.current) return
    if (action === 'deploy' && vmidConflict) return
    busy.current = true
    setSubmitting(true)
    setErr(null)
    try {
      const run = await api.submitRun({ ...payload, action })
      toast(<>
        {ACTION_LABEL[action] || action} submitted ·{' '}
        <Link className="underline" to={`/runs?run=${encodeURIComponent(run.id)}`}>{run.id}</Link>
      </>)
      navigate(`/runs?run=${encodeURIComponent(run.id)}`)
    } catch (e) {
      setErr(e)
    } finally {
      busy.current = false
      setSubmitting(false)
    }
  }

  return (
    <main className="range-container pb-12">
      <TopNav />
      <PageHeader
        title="New deploy"
        sub="Configure competition scale, student web portal, network VPN access, placement, and engine options."
        actions={<Link to="/" className="btn btn-ghost text-xs">← Active ranges</Link>}
      />

      <ErrorBanner error={err} onClose={() => setErr(null)} />

      {!!activeRuns.length && (
        <div className="mb-5 rounded-xl border border-accent/25 bg-accent-soft px-4 py-3 text-xs text-accent">
          <span className="font-semibold">{ACTION_LABEL[activeRuns[0].action] || activeRuns[0].action}</span>{' '}
          ({activeRuns[0].id}, {agoMs(activeRuns[0].started_at || activeRuns[0].created_at)}) is currently in flight for{' '}
          <span className="font-mono">{form.comp_id}</span>. Set distinct team identifiers / engine VMID or enable auto-block for concurrent deploys.
        </div>
      )}

      <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="min-w-0 space-y-5">
          {/* 1. Competition & Scale */}
          <Card className="rise p-5">
            <SectionHeading title="1. Competition & scale" sub="Choose a competition definition and how many team islands to build." />
            <div className="grid gap-4 sm:grid-cols-[minmax(0,1fr)_auto]">
              <Field label="Competition">
                <select className={inputCls} value={form.comp_id} required onChange={set('comp_id')}>
                  <option value="" disabled>Choose a competition…</option>
                  {comps.map((c) => <option key={c.id} value={c.id}>{c.name} ({c.id})</option>)}
                </select>
              </Field>
              <Field label="Teams">
                <Stepper value={form.teams} onChange={(v) => setForm((f) => ({ ...f, teams: v }))} />
              </Field>
            </div>
            {detail && (
              <div className="mt-4 rounded-xl border border-line bg-sunken/40 px-3.5 py-2.5 text-xs text-muted">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold text-fg">{boxes.length} boxes per team:</span>
                  <span className="font-mono">{boxes.map((b) => b.name).join(', ') || 'none'}</span>
                </div>
                {cf.scenario && <p className="mt-1.5 line-clamp-2 text-faint">{cf.scenario}</p>}
              </div>
            )}
          </Card>

          {/* 2. Student Dashboards & Network Access */}
          <Card className="rise rise-1 p-5">
            <SectionHeading
              title="2. Student dashboards & network access"
              sub="Per-run overrides for the browser console portal (web dashboard) and Headscale participant VPN (network access). Leaves git definitions untouched."
            />
            <div className="space-y-4">
              <div className="rounded-xl border border-line bg-sunken/35 p-3.5">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="text-sm font-semibold text-fg">Student web portal (web dashboard)</div>
                    <p className="text-xs text-faint">Browser noVNC console, packet viewer, and per-team login on the scoring engine (<code className="font-mono">portal</code>).</p>
                  </div>
                  <TriToggle
                    value={form.portal}
                    onChange={(v) => setForm((f) => ({ ...f, portal: v }))}
                    defaultLabel={`Default (${defaultPortal ? 'On' : 'Off'})`}
                  />
                </div>
                {effectivePortal && (
                  <div className="mt-3.5 space-y-3 border-t border-line pt-3.5">
                    <label className="flex cursor-pointer items-start gap-2.5 text-xs text-fg">
                      <input
                        type="checkbox"
                        className="mt-0.5 accent-[var(--accent)]"
                        checked={form.portal_open}
                        onChange={(e) => setForm((f) => ({ ...f, portal_open: e.target.checked }))}
                      />
                      <span>
                        <span className="font-semibold">Open console gate immediately</span>
                        <span className="block text-faint">Sets <code className="font-mono">TEZ_PORTAL_OPEN=1</code> so students can open box consoles as soon as deploy finishes.</span>
                      </span>
                    </label>
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <span className="text-xs text-muted">Firewall browser console (<code className="font-mono">portal_firewall_console</code>)</span>
                      <TriToggle
                        value={form.portal_firewall_console}
                        onChange={(v) => setForm((f) => ({ ...f, portal_firewall_console: v }))}
                        defaultLabel={`Default (${defaultFwConsole ? 'On' : 'Off'})`}
                      />
                    </div>
                    <Field label="Scoreboard URL override" hint="Optional external URL shown inside the student portal (portal_scoreboard_url).">
                      <input
                        className={`${inputCls} !py-1.5 font-mono text-xs`}
                        value={form.portal_scoreboard_url}
                        onChange={set('portal_scoreboard_url')}
                        placeholder="https://scoreboard.example.com"
                      />
                    </Field>
                  </div>
                )}
              </div>

              <div className="rounded-xl border border-line bg-sunken/35 p-3.5">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <div className="text-sm font-semibold text-fg">Network access / VPN (Headscale)</div>
                    <p className="text-xs text-faint">Provisions per-team VPN routing and enrollment commands for direct network access (<code className="font-mono">remote_access</code>).</p>
                  </div>
                  <TriToggle
                    value={form.remote_access}
                    onChange={(v) => setForm((f) => ({ ...f, remote_access: v }))}
                    defaultLabel={`Default (${defaultRemoteAccess ? 'On' : 'Off'})`}
                  />
                </div>
              </div>
            </div>
          </Card>

          {/* 3. Platform & Placement */}
          <Card className="rise rise-2 p-5">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-fg">3. Platform & placement</h2>
                <p className="mt-0.5 text-xs text-faint">Choose the backend estate, target nodes, and network/VMID addressing.</p>
              </div>
              <div className="inline-flex rounded-lg border border-line bg-sunken/60 p-0.5">
                <button
                  type="button"
                  onClick={() => setForm((f) => ({ ...f, platform: 'proxmox' }))}
                  className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${!isGcp ? 'bg-surface text-fg shadow-sm' : 'text-muted hover:text-fg'}`}>
                  Proxmox
                </button>
                <button
                  type="button"
                  onClick={() => setForm((f) => ({ ...f, platform: 'gcp', nodes: [], scoring_vmid: '', engine_node: '', team_node: '', engine_mgmt_ip: '' }))}
                  className={`rounded-md px-3 py-1.5 text-xs font-semibold transition ${isGcp ? 'bg-surface text-fg shadow-sm' : 'text-muted hover:text-fg'}`}>
                  Google Cloud (GCP)
                </button>
              </div>
            </div>

            {isGcp ? (
              <div className="space-y-3">
                <Field label="GCP target" hint="Project and zone come from the dashboard's node catalog.">
                  <div className="flex items-center gap-2.5 rounded-xl border border-line bg-sunken/50 px-3.5 py-2.5 text-sm">
                    {gcpTarget ? <>
                      <span className="font-mono text-xs font-semibold">{gcpTarget.name}</span>
                      <span className="font-mono text-xs text-faint">{gcpTarget.project}/{gcpTarget.zone}</span>
                      {!gcpTarget.has_credentials && <span className="chip bg-danger-soft px-2 py-0.5 text-danger">no key</span>}
                    </> : <span className="text-xs text-danger">No GCP target in the node catalog — add one under Targets…</span>}
                  </div>
                </Field>
                <Button type="button" className="!py-1.5 text-xs" onClick={() => { setDraft(allNodes.map((n) => ({ ...n, token: '', credentials: '' }))); setEditingTargets(true) }}>
                  <Icon name="net" className="h-3.5 w-3.5" />Edit targets…
                </Button>
              </div>
            ) : (
              <div className="space-y-4">
                <Field
                  label="Proxmox nodes"
                  hint={selectedNodes.length ? 'Teams fill selected nodes. Uncheck unreachable nodes before deploying.' : 'Nothing selected — falls back to service .env (single node).'}>
                  <div className="space-y-1.5">
                    {proxmoxNodes.length === 0 && <p className="text-xs text-faint">Node catalog is empty — add hosts under Edit targets…</p>}
                    {proxmoxNodes.map((n) => (
                      <label key={n.name} className="flex cursor-pointer items-center gap-2.5 rounded-xl border border-line bg-sunken/40 px-3 py-2 transition hover:border-faint/50">
                        <input type="checkbox" className="accent-[var(--accent)]" checked={form.nodes.includes(n.name)} onChange={() => toggleNode(n.name)} />
                        <span className="font-mono text-xs font-semibold">{n.name}</span>
                        {!n.has_token && <span className="chip bg-danger-soft px-2 py-0.5 text-danger">no token</span>}
                        <span className="ml-auto font-mono text-[11px] text-faint">{n.node}/{n.datastore}</span>
                      </label>
                    ))}
                  </div>
                </Field>

                <div className="flex flex-wrap items-center gap-2.5">
                  <Button type="button" className="!py-1.5 text-xs" onClick={() => { setDraft(allNodes.map((n) => ({ ...n, token: '', credentials: '' }))); setEditingTargets(true) }}>
                    <Icon name="net" className="h-3.5 w-3.5" />Edit targets…
                  </Button>
                  {selectedNodes.length > 0 && (
                    <select className={`${inputCls} !w-auto !py-1.5 text-xs`} value={form.engine_node} onChange={set('engine_node')} aria-label="Engine node">
                      <option value="">Engine node: auto (most teams)</option>
                      {selectedNodes.map((n) => <option key={n.name} value={n.name}>Engine on {n.name}</option>)}
                    </select>
                  )}
                </div>

                <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-line bg-sunken/35 px-3.5 py-2.5 text-xs text-fg">
                  <input
                    type="checkbox"
                    className="mt-0.5 accent-[var(--accent)]"
                    checked={form.auto_block}
                    disabled={!!form.team_identifiers.trim()}
                    onChange={(e) => setForm((f) => ({ ...f, auto_block: e.target.checked }))}
                  />
                  <span>
                    <span className="font-semibold">Auto-pick free team block (<code className="font-mono">--auto-block</code>)</span>
                    <span className="block text-faint">When team identifiers are left blank, automatically selects the first free VMID/subnet block to avoid collisions on shared nodes.</span>
                  </span>
                </label>

                <div className="grid gap-3 sm:grid-cols-2">
                  <Field label="Team identifiers" hint="Optional explicit block, e.g. 120,121 (overrides auto-block).">
                    <input
                      className={`${inputCls} !py-1.5 font-mono text-xs`}
                      value={form.team_identifiers}
                      onChange={(e) => setForm((f) => ({ ...f, team_identifiers: e.target.value.replace(/[^\d,]/g, '') }))}
                      placeholder="auto"
                    />
                  </Field>
                  <Field label="Engine VM ID" hint="Free Proxmox VMID (blank = auto).">
                    <input
                      inputMode="numeric"
                      className={`${inputCls} !py-1.5 font-mono text-xs`}
                      value={form.scoring_vmid}
                      onChange={(e) => setForm((f) => ({ ...f, scoring_vmid: e.target.value.replace(/\D/g, '') }))}
                      placeholder="auto"
                    />
                  </Field>
                  <Field label="Engine management IP" hint="Static 10.0.0.x address on mgmt LAN (avoid .249/.250).">
                    <input
                      className={`${inputCls} !py-1.5 font-mono text-xs`}
                      value={form.engine_mgmt_ip}
                      onChange={(e) => setForm((f) => ({ ...f, engine_mgmt_ip: e.target.value.replace(/[^\d.]/g, '') }))}
                      placeholder="10.0.0.252"
                    />
                  </Field>
                  <Field label="Team node pins" hint="Pin teams to nodes, e.g. 130=hdd-150,131=zfs-193.">
                    <input
                      className={`${inputCls} !py-1.5 font-mono text-xs`}
                      value={form.team_node}
                      onChange={set('team_node')}
                      placeholder="130=hdd-150"
                    />
                  </Field>
                </div>

                {boxVmids.length > 0 && (
                  <p className="text-[11px] leading-relaxed text-faint">
                    Derived box VMIDs: {boxVmids.map((t) => `team ${t.identifier} → ${t.vmids[0]}–${t.vmids[t.vmids.length - 1]}`).join(', ')}.
                  </p>
                )}
                {conflictCopy && (
                  <p className="rounded-xl border border-danger/25 bg-danger-soft px-3 py-2 text-xs font-semibold text-danger" role="alert">{conflictCopy}</p>
                )}
              </div>
            )}
          </Card>

          {/* 4. Lifecycle & Red Team */}
          <Card className="rise rise-3 p-5">
            <SectionHeading title="4. Competition start & red team" sub="Control whether scoring/red starts immediately and override red team settings for this deploy." />
            <div className="space-y-4">
              <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-line bg-sunken/35 px-3.5 py-2.5 text-xs text-fg">
                <input
                  type="checkbox"
                  className="mt-0.5 accent-[var(--accent)]"
                  checked={form.start_after_deploy}
                  onChange={(e) => setForm((f) => ({ ...f, start_after_deploy: e.target.checked }))}
                />
                <span>
                  <span className="font-semibold">Start scoring & arm red right after deploy</span>
                  <span className="block text-faint">Off (default) passes <code className="font-mono">--hold-start</code> so the range lands prepared and paused until you start it.</span>
                </span>
              </label>

              <div className="grid gap-3 sm:grid-cols-3">
                <Field label="Red C2" hint={`Compfile: ${cf['red.c2'] || 'default'}`}>
                  <select className={`${inputCls} !py-1.5 text-xs`} value={form.red_c2} onChange={set('red_c2')}>
                    <option value="default">Compfile default</option>
                    <option value="on">Enabled (on)</option>
                    <option value="off">Disabled (off)</option>
                  </select>
                </Field>
                <Field label="Assume breach" hint={`Compfile: ${cf['red.assume_breach'] || 'default'}`}>
                  <select className={`${inputCls} !py-1.5 text-xs`} value={form.red_assume_breach} onChange={set('red_assume_breach')}>
                    <option value="default">Compfile default</option>
                    <option value="full">Full</option>
                    <option value="off">Off</option>
                  </select>
                </Field>
                <Field label="C2 engine" hint={`Compfile: ${cf['red.c2_engine'] || 'default'}`}>
                  <select className={`${inputCls} !py-1.5 text-xs`} value={form.red_c2_engine} onChange={set('red_c2_engine')}>
                    <option value="default">Compfile default</option>
                    <option value="sliver">Sliver</option>
                    <option value="mythic">Mythic</option>
                  </select>
                </Field>
              </div>

              {!isGcp && (
                <div className="grid gap-3 sm:grid-cols-2">
                  <Field label="Red01 VM ID" hint="Optional pin (Compfile red01_vmid).">
                    <input
                      inputMode="numeric"
                      className={`${inputCls} !py-1.5 font-mono text-xs`}
                      value={form.red01_vmid}
                      onChange={(e) => setForm((f) => ({ ...f, red01_vmid: e.target.value.replace(/\D/g, '') }))}
                      placeholder="auto"
                    />
                  </Field>
                  <Field label="Red01 IP" hint="Optional pin from red band 10.0.0.240–249.">
                    <input
                      className={`${inputCls} !py-1.5 font-mono text-xs`}
                      value={form.red01_ip}
                      onChange={(e) => setForm((f) => ({ ...f, red01_ip: e.target.value.replace(/[^\d.]/g, '') }))}
                      placeholder="auto"
                    />
                  </Field>
                </div>
              )}
            </div>
          </Card>

          {/* 5. Build & Engine Options */}
          <Card className="rise rise-3 p-5">
            <SectionHeading title="5. Build & advanced engine options" sub="Engine ref, template replanting, provisioning tuning, and phase recovery." />
            <div className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-2">
                <Field label="Engine ref" hint="Git branch, SHA, or tag (blank = service default).">
                  <input className={`${inputCls} !py-1.5 font-mono text-xs`} value={form.engine_ref} onChange={set('engine_ref')} placeholder="main" />
                </Field>
                <Field label="Nakon parallelism" hint="Concurrent box provisioning jobs (nakon_jobs).">
                  <input
                    inputMode="numeric"
                    className={`${inputCls} !py-1.5 font-mono text-xs`}
                    value={form.nakon_jobs}
                    onChange={(e) => setForm((f) => ({ ...f, nakon_jobs: e.target.value.replace(/\D/g, '') }))}
                    placeholder={cf.nakon_jobs || '4'}
                  />
                </Field>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-sunken/35 px-3.5 py-2.5">
                <div>
                  <div className="text-xs font-semibold text-fg">APT package cache (<code className="font-mono">apt_cache</code>)</div>
                  <p className="text-[11px] text-faint">Disable for full realism if boxes shouldn't use the local APT cache.</p>
                </div>
                <TriToggle
                  value={form.apt_cache}
                  onChange={(v) => setForm((f) => ({ ...f, apt_cache: v }))}
                  defaultLabel={`Default (${defaultAptCache ? 'On' : 'Off'})`}
                />
              </div>

              <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-line bg-sunken/35 px-3.5 py-2.5 text-xs text-fg">
                <input
                  type="checkbox"
                  className="mt-0.5 accent-[var(--accent)]"
                  checked={form.replant_goldens}
                  onChange={(e) => setForm((f) => ({ ...f, replant_goldens: e.target.checked }))}
                />
                <span>
                  <span className="font-semibold">Replant golden templates (<code className="font-mono">--replant-goldens</code>)</span>
                  <span className="block text-faint">Ignore cached golden plant checkpoints and re-run vulnerability/service planting.</span>
                </span>
              </label>

              <div className="grid gap-3 sm:grid-cols-3">
                {!isGcp && (
                  <Field label="Thin headroom" hint="TEZ_THIN_HEADROOM (0..1 for ZFS/lvmthin).">
                    <input
                      className={`${inputCls} !py-1.5 font-mono text-xs`}
                      value={form.thin_headroom}
                      onChange={(e) => setForm((f) => ({ ...f, thin_headroom: e.target.value.replace(/[^\d.]/g, '') }))}
                      placeholder="strict"
                    />
                  </Field>
                )}
                <Field label="From phase" hint="Start at phase 1–8 (blank = phase 1).">
                  <input
                    inputMode="numeric"
                    className={`${inputCls} !py-1.5 font-mono text-xs`}
                    value={form.from_phase}
                    onChange={(e) => setForm((f) => ({ ...f, from_phase: e.target.value.replace(/\D/g, '') }))}
                    placeholder="1"
                  />
                </Field>
                <div className="flex items-end pb-1">
                  <label className="flex cursor-pointer items-center gap-2 text-xs text-fg">
                    <input
                      type="checkbox"
                      className="accent-[var(--accent)]"
                      disabled={!form.from_phase.trim()}
                      checked={form.force_from_phase}
                      onChange={(e) => setForm((f) => ({ ...f, force_from_phase: e.target.checked }))}
                    />
                    <span>Force from phase</span>
                  </label>
                </div>
              </div>
            </div>
          </Card>
        </div>

        {/* Sticky summary sidebar */}
        <div className="xl:sticky xl:top-6">
          <Card className="rise rise-2 space-y-4 p-5">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-base font-semibold">Deploy summary</h2>
              <span className="chip border border-line bg-sunken px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-faint">
                {isGcp ? 'GCP' : 'Proxmox'}
              </span>
            </div>

            {detail ? (
              <div className="grid grid-cols-3 gap-2 rounded-xl border border-line bg-sunken/50 p-3 text-center">
                <div title={`${teams} × ${boxes.length} boxes, + engine`}>
                  <div className="text-lg font-semibold tabular-nums">{teams * boxes.length}</div>
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-faint">VMs</div>
                </div>
                <div title="Team boxes only">
                  <div className="text-lg font-semibold tabular-nums">{fmtMem(teams * sum('memory_mb'))}</div>
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-faint">RAM</div>
                </div>
                <div>
                  <div className="text-lg font-semibold tabular-nums">{teams * sum('cpu')}</div>
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-faint">vCPU</div>
                </div>
              </div>
            ) : (
              <p className="rounded-xl border border-dashed border-line px-3 py-4 text-center text-xs text-faint">
                Select a competition to calculate VM, RAM, and vCPU footprint.
              </p>
            )}

            <dl className="space-y-1.5 text-xs">
              <div className="flex justify-between gap-2">
                <dt className="text-faint">Web portal</dt>
                <dd className={`font-semibold ${effectivePortal ? 'text-accent' : 'text-muted'}`}>
                  {effectivePortal ? (form.portal_open ? 'Enabled (gate open)' : 'Enabled (gate closed)') : 'Disabled'}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-faint">Network VPN</dt>
                <dd className={`font-semibold ${effectiveRemoteAccess ? 'text-accent' : 'text-muted'}`}>
                  {effectiveRemoteAccess ? 'Enabled (Headscale)' : 'Disabled'}
                </dd>
              </div>
              <div className="flex justify-between gap-2">
                <dt className="text-faint">Start on deploy</dt>
                <dd className="font-medium text-fg">{form.start_after_deploy ? 'Immediate' : 'Held (--hold-start)'}</dd>
              </div>
              {!isGcp && (
                <div className="flex justify-between gap-2">
                  <dt className="text-faint">Block selection</dt>
                  <dd className="font-mono text-fg">
                    {form.team_identifiers.trim() || (form.auto_block ? 'auto-block' : 'default')}
                  </dd>
                </div>
              )}
            </dl>

            <div className="space-y-1.5 border-t border-line pt-3">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-faint">Command preview</div>
              <code className="block break-all rounded-xl border border-line bg-sunken/60 p-2.5 font-mono text-[11px] leading-relaxed text-muted">
                {cliPreview}
              </code>
              {Object.keys(overrides).length > 0 && (
                <div className="rounded-xl border border-line bg-sunken/40 p-2.5 text-[11px]">
                  <div className="mb-1 font-semibold text-faint">Per-run Compfile overrides</div>
                  <div className="space-y-0.5 font-mono text-fg">
                    {Object.entries(overrides).map(([k, v]) => (
                      <div key={k}>{k} {v}</div>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <div className="space-y-2 border-t border-line pt-3">
              <div className="flex gap-2">
                <Button variant="primary" className="flex-1 !py-2" disabled={!canSubmit} onClick={() => setConfirm(true)}>
                  <Icon name="rocket" />{submitting ? 'Submitting…' : `Deploy ${teams} team${teams === 1 ? '' : 's'}`}
                </Button>
                <Button disabled={!form.comp_id || noBoxes || noTarget || submitting} onClick={() => submit('plan')} title="Renders the deploy plan without touching any infrastructure.">
                  <Icon name="play" />Dry run
                </Button>
              </div>
              <p className="text-[11px] leading-relaxed text-faint">
                Failed deploys automatically submit their reclaiming destroy — cancel instead to inspect a half-built range.
              </p>
              {noBoxes && <p className="text-xs text-danger">This competition has no boxes yet.</p>}
              {noTarget && <p className="text-xs text-danger">Add a GCP target with credentials under Edit targets… first.</p>}
            </div>
          </Card>
        </div>
      </div>

      <Modal open={confirm} onClose={() => setConfirm(false)} title={`Deploy ${detail?.name || form.comp_id}?`}>
        <p className="text-sm leading-relaxed text-muted">
          This builds real VMs on {isGcp ? 'Google Cloud' : 'Proxmox'}: <b className="text-fg">{teams} team{teams === 1 ? '' : 's'}</b> × {boxes.length} boxes, plus the scoring engine
          {!isGcp && form.scoring_vmid && <> (VMID <span className="font-mono">{form.scoring_vmid}</span>)</>}.
        </p>
        <code className="mt-4 block break-all rounded-xl border border-line bg-sunken/60 p-3 font-mono text-[11px] text-muted">
          {cliPreview}
        </code>
        <div className="mt-6 flex justify-end gap-3">
          <Button onClick={() => setConfirm(false)}>Cancel</Button>
          <Button variant="primary" autoFocus disabled={submitting || !!vmidConflict} onClick={() => { setConfirm(false); submit('deploy') }}>
            <Icon name="rocket" />Deploy
          </Button>
        </div>
      </Modal>

      <Modal open={editingTargets} onClose={() => setEditingTargets(false)} title="Deploy targets" wide>
        <p className="mb-3 text-xs leading-relaxed text-faint">
          Held by the dashboard (0600), never in the engine env. Tokens and service-account keys are write-only: leave blank to keep the stored one.
        </p>
        <div className="space-y-3">
          {draft.map((n, i) => (
            <div key={i} className="space-y-2 rounded-xl border border-line bg-sunken/45 p-3">
              {(n.platform || 'proxmox') === 'gcp' ? <>
                <div className="grid grid-cols-4 gap-2">
                  <input className={`${inputCls} font-mono`} placeholder="target name" value={n.name || ''} onChange={setRow(i, 'name')} />
                  <input className={`${inputCls} font-mono`} placeholder="project" value={n.project || ''} onChange={setRow(i, 'project')} />
                  <input className={`${inputCls} font-mono`} placeholder="zone (us-central1-a)" value={n.zone || ''} onChange={setRow(i, 'zone')} />
                  <Button type="button" onClick={() => setDraft((rows) => rows.filter((_, j) => j !== i))}>Remove</Button>
                </div>
                <textarea rows={3} className={`${inputCls} font-mono`}
                  placeholder={n.has_credentials ? 'service-account JSON (kept)' : 'service-account JSON'}
                  value={n.credentials || ''} onChange={setRow(i, 'credentials')} />
              </> : <>
                <div className="grid grid-cols-4 gap-2">
                  <input className={`${inputCls} font-mono`} placeholder="name" value={n.name || ''} onChange={setRow(i, 'name')} />
                  <input className={`${inputCls} font-mono`} placeholder="https://host:8006" value={n.endpoint || ''} onChange={setRow(i, 'endpoint')} />
                  <input className={`${inputCls} font-mono`} placeholder="pve node" value={n.node || ''} onChange={setRow(i, 'node')} />
                  <input className={`${inputCls} font-mono`} placeholder="datastore" value={n.datastore || ''} onChange={setRow(i, 'datastore')} />
                </div>
                <div className="grid grid-cols-4 gap-2">
                  <input className={`${inputCls} font-mono`} placeholder="engine base vmid" value={n.engine_base_vmid || ''} onChange={setRow(i, 'engine_base_vmid')} />
                  <input className={`${inputCls} font-mono`} placeholder="engine mgmt IP" value={n.engine_mgmt_ip || ''} onChange={setRow(i, 'engine_mgmt_ip')} />
                  <input type="password" className={`${inputCls} font-mono`} placeholder={n.has_token ? 'token (kept)' : 'API token'} value={n.token || ''} onChange={setRow(i, 'token')} />
                  <Button type="button" onClick={() => setDraft((rows) => rows.filter((_, j) => j !== i))}>Remove</Button>
                </div>
              </>}
            </div>
          ))}
        </div>
        <div className="mt-4 flex items-center justify-between gap-3">
          <div className="flex gap-2">
            <Button type="button" onClick={() => setDraft((rows) => [...rows, { platform: 'proxmox', name: '', endpoint: '', node: '', datastore: '', engine_base_vmid: '', engine_mgmt_ip: '' }])}>Add node</Button>
            <Button type="button" onClick={() => setDraft((rows) => [...rows, { platform: 'gcp', name: '', project: '', zone: '', credentials: '' }])}>Add GCP target</Button>
          </div>
          <div className="flex gap-3">
            <Button type="button" onClick={() => setEditingTargets(false)}>Cancel</Button>
            <Button type="button" variant="primary" onClick={saveCatalog}>Save</Button>
          </div>
        </div>
      </Modal>
    </main>
  )
}
