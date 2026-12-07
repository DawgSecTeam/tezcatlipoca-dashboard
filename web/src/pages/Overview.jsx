import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api'
import { useComp } from './CompLayout'
import Topology, { TopologyLegend } from '../components/Topology'
import CompRanges from '../components/CompRanges'
import { Button, Card, ErrorBanner, Field, inputCls } from '../components/ui'
import { DifficultyMeter, Icon, PageHeader, agoMs, fmtMem, useSaveHotkey, useToast } from '../components/kit'
import { ACTION_LABEL, StatePill } from '../components/runui'

const KNOWN = [
  ['name', 'Name'], ['scenario', 'Scenario'], ['difficulty', 'Difficulty'],
  ['domain_prefix', 'Domain prefix'], ['domain_suffix', 'Domain suffix'],
]

function InfoEditor({ comp, onSaved, onCancel }) {
  const [items, setItems] = useState(comp.compfile)
  const [err, setErr] = useState(null)
  const toast = useToast()
  const get = (k) => items.find(([key]) => key === k)?.[1] ?? ''
  const set = (k, v) => setItems(items.some(([key]) => key === k) ? items.map(([key, val]) => [key, key === k ? v : val]) : [...items, [k, v]])
  const extra = items.filter(([k]) => !KNOWN.some(([kk]) => kk === k))
  const save = async () => {
    if (!get('name').trim()) {
      setErr(new Error('Name is required — a competition without one falls back to its folder id.'))
      return
    }
    setErr(null)
    try { await api.putCompfile(comp.id, items.filter(([, v]) => v !== '')); toast('Competition info saved'); onSaved() } catch (e) { setErr(e) }
  }
  useSaveHotkey(save, true)

  return (
    <Card className="rise max-w-3xl space-y-4 p-5">
      <ErrorBanner error={err} />
      <Field label="Name"><input className={inputCls} value={get('name')} onChange={(e) => set('name', e.target.value)} autoFocus /></Field>
      <Field label="Scenario" hint="The story competitors are told.">
        <textarea rows={4} className={inputCls} value={get('scenario')} onChange={(e) => set('scenario', e.target.value)} />
      </Field>
      <Field label={`Difficulty · ${get('difficulty') || '—'}/10`}>
        <input type="range" min="1" max="10" value={get('difficulty') || 5} onChange={(e) => set('difficulty', e.target.value)} className="w-full accent-[var(--accent)]" />
      </Field>
      <Field label="Team domain" hint={<>Each team gets <span className="font-mono">{get('domain_prefix')}&lt;team&gt;{get('domain_suffix')}</span>. Leave both blank for <span className="font-mono">team&lt;id&gt;.local</span>.</>}>
        <div className="flex items-center gap-2 font-mono">
          <input className={inputCls} value={get('domain_prefix')} onChange={(e) => set('domain_prefix', e.target.value)} placeholder="prefix-" />
          <span className="shrink-0 text-xs text-faint">&lt;team&gt;</span>
          <input className={inputCls} value={get('domain_suffix')} onChange={(e) => set('domain_suffix', e.target.value)} placeholder=".corp.local" />
        </div>
      </Field>
      {extra.length > 0 && <p className="text-xs text-faint">Other Compfile keys ({extra.map(([k]) => k).join(', ')}) are kept as they are.</p>}
      <div className="flex justify-end gap-2.5 pt-1">
        <Button onClick={onCancel}>Cancel</Button>
        <Button variant="primary" onClick={save}>Save</Button>
      </div>
    </Card>
  )
}

function StatCard({ icon, n, label, hint, warn, to }) {
  return (
    <Link to={to} className="panel tile-hover group flex items-center gap-3.5 px-4 py-3.5">
      <div className={`grid h-9 w-9 shrink-0 place-items-center rounded-lg border border-line ${warn ? 'bg-warn-soft text-warn' : 'bg-sunken/70 text-faint group-hover:text-accent'}`}>
        <Icon name={icon} className="h-4 w-4" />
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex items-baseline gap-2">
          <span className="text-xl font-semibold tabular-nums leading-none">{n}</span>
          <span className="text-xs font-medium text-muted">{label}</span>
        </div>
        {hint && <div className={`mt-0.5 truncate text-[11px] ${warn ? 'text-warn' : 'text-faint'}`}>{hint}</div>}
      </div>
      <Icon name="chevron" className="h-3.5 w-3.5 shrink-0 text-faint opacity-60 transition group-hover:translate-x-0.5 group-hover:text-accent group-hover:opacity-100" />
    </Link>
  )
}

function DeployCard({ comp }) {
  const managed = comp.boxes
  const sum = (k) => managed.reduce((a, b) => a + (Number(b[k]) || 0), 0)
  const rows = [
    ['Boxes / team', `${managed.length}`],
    ['RAM / team', fmtMem(sum('memory_mb'))],
    ['vCPU / team', `${sum('cpu')}`],
  ]
  return (
    <Card className="rise rise-2 space-y-4 p-5">
      <div>
        <h2 className="text-sm font-semibold">Deploy range</h2>
        <p className="mt-1 text-xs text-muted">Configure teams, target nodes or GCP, student portal, VPN, and red-team options.</p>
      </div>
      <div className="grid grid-cols-3 gap-2 rounded-field border border-line bg-sunken/50 p-2.5">
        {rows.map(([k, v]) => (
          <div key={k} className="text-center">
            <div className="text-base font-semibold tabular-nums">{v}</div>
            <div className="text-[10px] font-semibold uppercase tracking-wider text-faint">{k}</div>
          </div>
        ))}
      </div>
      <Link to={`/deploy?comp=${encodeURIComponent(comp.id)}`} className="btn btn-primary w-full">
        <Icon name="rocket" />Configure &amp; deploy
      </Link>
    </Card>
  )
}

function RecentRuns({ compId }) {
  const [runs, setRuns] = useState([])
  useEffect(() => { api.runs().then((rs) => setRuns(rs.filter((r) => r.comp_id === compId))).catch(() => {}) }, [compId])
  return (
    <Card className="rise rise-3 p-5">
      <div className="mb-3 flex items-baseline justify-between gap-2">
        <h3 className="text-sm font-semibold">Recent runs</h3>
        {runs.length > 0 && <Link to="/runs" className="text-xs font-medium text-accent hover:underline">All runs →</Link>}
      </div>
      {runs.length === 0
        ? <p className="text-xs text-faint">No runs for this competition yet.</p>
        : (
          <ul className="divide-y divide-line">
            {runs.slice(0, 6).map((r) => (
              <li key={r.id}>
                <Link to={`/c/${compId}/runs/${r.id}`}
                  className="flex w-full items-center gap-3 py-2.5 text-sm transition hover:text-accent">
                  <span className={`h-2 w-2 shrink-0 rounded-full ${r.state === 'running' || r.state === 'queued' ? 'animate-pulse bg-accent' : r.state === 'succeeded' ? 'bg-accent' : r.state === 'failed' ? 'bg-danger' : 'bg-line'}`} />
                  <span className="font-medium">{ACTION_LABEL[r.action] || r.action}</span>
                  <StatePill state={r.state} />
                  <span className="ml-auto text-xs text-faint">{agoMs(r.started_at || r.created_at)}</span>
                  <Icon name="chevron" className="h-3.5 w-3.5 shrink-0 text-faint" />
                </Link>
              </li>
            ))}
          </ul>
        )}
    </Card>
  )
}

export default function Overview() {
  const { comp, reload } = useComp()
  const navigate = useNavigate()
  const [editing, setEditing] = useState(false)
  const cf = Object.fromEntries(comp.compfile)
  const domain = cf.domain_prefix || cf.domain_suffix ? `${cf.domain_prefix || ''}<team>${cf.domain_suffix || ''}` : 'team<id>.local'
  const base = `/c/${comp.id}`
  const bareBoxes = comp.boxes.filter((b) => !b.unmanaged && !(comp.box_vulns[b.name] || []).length).length

  return (
    <div className="pb-6">
      <PageHeader title={comp.name}
        sub={<span className="flex flex-wrap items-center gap-2.5">
          <DifficultyMeter value={cf.difficulty} />
          <span className="chip border border-line bg-surface px-2.5 py-0.5 font-mono text-muted">{domain}</span>
          {cf.packet_source && <span className="chip border border-line bg-surface px-2.5 py-0.5 text-muted" title="This comp was compiled from a packet profile">from <span className="ml-1 font-mono">{cf.packet_source}</span></span>}
        </span>}
        actions={!editing && <Button onClick={() => setEditing(true)}><Icon name="edit" />Edit info</Button>} />

      {editing
        ? <div className="mb-6"><InfoEditor comp={comp} onCancel={() => setEditing(false)} onSaved={() => { setEditing(false); reload() }} /></div>
        : <p className="rise rise-1 mb-5 max-w-3xl text-sm leading-relaxed text-muted">
            {cf.scenario || <button onClick={() => setEditing(true)} className="italic text-faint hover:text-accent">No scenario yet. Write one →</button>}
          </p>}

      {/* Authoring summary strip right above the fold */}
      <div className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard icon="boxes" n={comp.boxes.length} label="Boxes" hint="per team" to={`${base}/boxes`} />
        <StatCard icon="service" n={comp.services} label="Services" hint="scored + planted" to={`${base}/boxes`} />
        <StatCard icon="shield" n={comp.misconfigs} label="Misconfigs" warn={bareBoxes > 0}
          hint={bareBoxes ? `${bareBoxes} box${bareBoxes === 1 ? ' has' : 'es have'} none` : 'all managed covered'} to={`${base}/boxes`} />
        <StatCard icon="injects" n={comp.injects} label="Injects" hint="timed briefings" to={`${base}/injects`} />
      </div>

      <div className="grid grid-cols-1 items-start gap-5 xl:grid-cols-[minmax(0,1fr)_390px]">
        <div className="min-w-0 space-y-5">
          {/* Deployed ranges of this competition come first so operators spot live instances immediately. */}
          <CompRanges compId={comp.id} />

          <Card className="rise rise-1 p-5">
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-baseline gap-3">
                <h2 className="text-sm font-semibold">Network topology</h2>
                <Link to={`${base}/boxes`} className="text-xs font-medium text-accent hover:underline">Manage boxes →</Link>
              </div>
              <TopologyLegend boxes={comp.boxes} />
            </div>
            <p className="mb-2 text-xs text-faint">Every team gets an identical copy of this network. Click a box to edit its OS, services, or misconfigs.</p>
            <Topology boxes={comp.boxes} onSelect={(b) => navigate(`${base}/boxes/${b.name}`)} />
          </Card>

          <RecentRuns compId={comp.id} />
        </div>
        <div className="xl:sticky xl:top-6"><DeployCard comp={comp} /></div>
      </div>
    </div>
  )
}
