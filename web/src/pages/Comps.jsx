import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, onTokenChanged } from '../api'
import TopNav from '../components/Nav'
import { Button, Card, ErrorBanner, Field, Modal, SearchInput, inputCls } from '../components/ui'
import { DifficultyMeter, EmptyState, Icon, PageHeader, timeAgo, useSlashFocus } from '../components/kit'

const slugify = (s) => s.toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 64)

function NewCompModal({ open, onClose }) {
  const [form, setForm] = useState({ id: '', name: '', scenario: '', difficulty: 5 })
  const [idTouched, setIdTouched] = useState(false)
  const [err, setErr] = useState(null)
  const navigate = useNavigate()
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const submit = async (e) => {
    e.preventDefault()
    try {
      const c = await api.createComp({ ...form, difficulty: Number(form.difficulty) })
      navigate(`/c/${c.id}`)
    } catch (e) { setErr(e) }
  }
  return (
    <Modal open={open} onClose={onClose} title="New competition">
      <form onSubmit={submit} className="space-y-4">
        <ErrorBanner error={err} />
        <Field label="Name">
          <input className={inputCls} value={form.name} required autoFocus placeholder="ACME Qualifier 2027"
            onChange={(e) => setForm({ ...form, name: e.target.value, id: idTouched ? form.id : slugify(e.target.value) })} />
        </Field>
        <Field label="Folder" hint={<>Created as <span className="font-mono">competitions/{form.id || '…'}/</span></>}>
          <input className={`${inputCls} font-mono`} value={form.id} required pattern="[A-Za-z0-9][A-Za-z0-9._\-]*" placeholder="acme-quals-2027"
            onChange={(e) => { setIdTouched(true); setForm({ ...form, id: e.target.value }) }} />
        </Field>
        <Field label="Scenario" hint="The story competitors are told. Shown on the overview and in the packet.">
          <textarea className={inputCls} rows={3} value={form.scenario} onChange={set('scenario')} placeholder="Defend ACME's e-commerce stack while…" />
        </Field>
        <Field label={`Difficulty · ${form.difficulty}/10`}>
          <input type="range" min="1" max="10" value={form.difficulty} onChange={set('difficulty')} className="w-full accent-[var(--accent)]" />
        </Field>
        <div className="flex justify-end gap-2.5 pt-2">
          <Button type="button" onClick={onClose}>Cancel</Button>
          <Button variant="primary"><Icon name="plus" />Create competition</Button>
        </div>
      </form>
    </Modal>
  )
}

function Stat({ icon, n, label }) {
  return (
    <span className="inline-flex items-center gap-1" title={`${n} ${label}`}>
      <Icon name={icon} className="h-3.5 w-3.5 text-faint" />
      <span className="font-semibold tabular-nums text-fg">{n}</span>
      <span className="text-faint">{label}</span>
    </span>
  )
}

export default function Comps() {
  const [comps, setComps] = useState(null)
  const [ranges, setRanges] = useState([])
  const [err, setErr] = useState(null)
  const [q, setQ] = useState('')
  const [onlyLive, setOnlyLive] = useState(false)
  const [sort, setSort] = useState('recent')
  const [creating, setCreating] = useState(false)
  const searchRef = useRef()
  useSlashFocus(searchRef)
  useEffect(() => { api.comps().then(setComps).catch(setErr) }, [])
  useEffect(() => { api.ranges().then(setRanges).catch(() => {}) }, [])
  useEffect(() => onTokenChanged(() => {
    api.comps().then(setComps).catch(setErr)
    api.ranges().then(setRanges).catch(() => {})
  }), [])
  useEffect(() => { document.title = 'Competitions · tezcatlipoca' }, [])

  const rangeState = useMemo(() => {
    const map = {}
    for (const r of ranges) {
      if (r.state === 'teardown_failed') map[r.comp_id] = 'teardown_failed'
      else if (r.live && !map[r.comp_id]) map[r.comp_id] = 'up'
    }
    return map
  }, [ranges])

  const liveCount = useMemo(
    () => (comps || []).filter((c) => !!rangeState[c.id]).length,
    [comps, rangeState],
  )

  const needle = q.trim().toLowerCase()
  const shown = useMemo(() => (comps || [])
    .filter((c) => (!onlyLive || !!rangeState[c.id]) && `${c.name} ${c.id} ${c.scenario}`.toLowerCase().includes(needle))
    .sort((a, b) => {
      if (sort === 'live') {
        const rank = (c) => (rangeState[c.id] === 'teardown_failed' ? 2 : rangeState[c.id] === 'up' ? 1 : 0)
        const d = rank(b) - rank(a)
        if (d) return d
      }
      return sort === 'name' ? a.name.localeCompare(b.name) : b.modified - a.modified
    }), [comps, onlyLive, rangeState, needle, sort])

  return (
    <main className="page-shell">
      <TopNav actions={<Button variant="primary" onClick={() => setCreating(true)}><Icon name="plus" />New competition</Button>} />

      <PageHeader
        title="Competitions"
        sub={comps ? `${comps.length} competition${comps.length === 1 ? '' : 's'} · author boxes, services, misconfigs, and injects, then deploy to Proxmox or Google Cloud` : 'Loading definitions…'}
      />

      <Card className="rise rise-1 mb-5 flex flex-wrap items-center justify-between gap-3 px-3.5 py-2.5">
        <div className="flex flex-wrap items-center gap-1.5">
          <button onClick={() => setOnlyLive(false)} aria-pressed={!onlyLive}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${!onlyLive ? 'bg-accent-soft text-accent' : 'text-muted hover:bg-sunken hover:text-fg'}`}>
            All
            {comps && <span className="rounded-full bg-sunken px-1.5 py-0.5 text-[10px] tabular-nums text-faint">{comps.length}</span>}
          </button>
          <button onClick={() => setOnlyLive(true)} aria-pressed={onlyLive}
            className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${onlyLive ? 'bg-accent-soft text-accent' : 'text-muted hover:bg-sunken hover:text-fg'}`}>
            Range up
            {comps && <span className={`rounded-full px-1.5 py-0.5 text-[10px] tabular-nums ${liveCount ? 'bg-accent-soft text-accent' : 'bg-sunken text-faint'}`}>{liveCount}</span>}
          </button>
          <span className="mx-1 hidden h-4 w-px bg-line sm:block" aria-hidden="true" />
          <div className="flex items-center gap-0.5 rounded-lg border border-line bg-sunken/50 p-0.5">
            {[['recent', 'Recent'], ['live', 'Live first'], ['name', 'A–Z']].map(([k, l]) => (
              <button key={k} onClick={() => setSort(k)}
                className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${sort === k ? 'bg-surface font-semibold text-fg shadow-sm' : 'text-muted hover:text-fg'}`}>
                {l}
              </button>
            ))}
          </div>
        </div>
        <SearchInput inputRef={searchRef} value={q} onChange={setQ} placeholder="Search name, folder, or scenario…" hotkey="/" className="w-full sm:w-72" />
      </Card>

      <ErrorBanner error={err} />
      {!comps && !err && (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
          {[0, 1, 2, 3, 4, 5].map((i) => <div key={i} className="panel h-44 animate-pulse bg-surface/70" />)}
        </div>
      )}

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {shown.map((c) => {
          const st = rangeState[c.id]
          const stripe = st === 'teardown_failed' ? 'border-t-[3px] border-t-danger' : st === 'up' ? 'border-t-[3px] border-t-accent' : ''
          return (
            <Link key={c.id} to={`/c/${c.id}`} className={`panel group flex flex-col p-5 transition duration-150 hover:border-accent/40 hover:shadow-md ${stripe}`}>
              <div className="flex items-start justify-between gap-2.5">
                <div className="min-w-0">
                  <div className="flex min-w-0 items-center gap-2">
                    <h2 className="display truncate text-xl group-hover:text-accent">{c.name}</h2>
                    {st === 'up' && (
                      <span className="chip shrink-0 bg-accent-soft px-2 py-0.5 text-accent" title="This competition has a range on the Active board">
                        <span className="mr-1 h-1.5 w-1.5 animate-pulse rounded-full bg-accent" />range up
                      </span>
                    )}
                    {st === 'teardown_failed' && (
                      <span className="chip shrink-0 bg-danger-soft px-2 py-0.5 text-danger" title="Its range's teardown failed — something survived the destroy">
                        teardown failed
                      </span>
                    )}
                  </div>
                  <p className="mt-0.5 truncate text-xs text-faint">
                    <span className="font-mono">{c.id}</span> · edited {timeAgo(c.modified)}
                  </p>
                </div>
                <DifficultyMeter value={c.difficulty} />
              </div>
              {c.scenario
                ? <p className="mt-3 line-clamp-2 text-xs leading-relaxed text-muted">{c.scenario}</p>
                : <p className="mt-3 text-xs italic text-faint">No scenario written yet.</p>}
              <div className="mt-auto flex flex-wrap items-center gap-x-4 gap-y-1.5 border-t border-line pt-3.5 text-xs">
                <Stat icon="box" n={c.boxes} label={c.boxes === 1 ? 'box' : 'boxes'} />
                <Stat icon="service" n={c.services} label="svc" />
                <Stat icon="shield" n={c.misconfigs} label="misc" />
                <Stat icon="injects" n={c.injects} label="inj" />
                <Icon name="chevron" className="ml-auto h-3.5 w-3.5 text-faint transition group-hover:translate-x-0.5 group-hover:text-accent" />
              </div>
            </Link>
          )
        })}
      </div>

      {comps && !shown.length && (
        <Card>
          <EmptyState icon="search" title={q ? `Nothing matches “${q}”` : onlyLive ? 'No competitions with live ranges' : 'No competitions yet'}
            action={(q || onlyLive) ? <Button onClick={() => { setQ(''); setOnlyLive(false) }}>Clear filters</Button> : <Button variant="primary" onClick={() => setCreating(true)}><Icon name="plus" />New competition</Button>}>
            {q ? 'Try a folder name or a word from the scenario.' : onlyLive ? 'Deploy a competition from Live or its overview page.' : 'Create one, or compile a packet with compile-packet.py.'}
          </EmptyState>
        </Card>
      )}
      <NewCompModal open={creating} onClose={() => setCreating(false)} />
    </main>
  )
}
