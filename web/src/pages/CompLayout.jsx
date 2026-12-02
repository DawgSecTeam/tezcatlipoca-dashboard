import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useMatch, useNavigate, useParams } from 'react-router-dom'
import { api, kindOf } from '../api'
import { ErrorBanner, Spinner } from '../components/ui'
import { Icon, Logo } from '../components/kit'
import TopNav from '../components/Nav'
import Bell from '../components/Bell'

const CompCtx = createContext(null)
export const useComp = () => useContext(CompCtx)

function CompSwitcher({ current }) {
  const [comps, setComps] = useState([])
  const navigate = useNavigate()
  useEffect(() => { api.comps().then(setComps).catch(() => {}) }, [])
  return (
    <div className="relative">
      <select value={current} onChange={(e) => navigate(`/c/${e.target.value}`)} aria-label="Switch competition"
        className="field cursor-pointer appearance-none truncate py-2 pr-8 font-semibold">
        {comps.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        {!comps.some((c) => c.id === current) && <option value={current}>{current}</option>}
      </select>
      <svg className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-faint" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden="true"><path d="M7 8l3-3 3 3M7 12l3 3 3-3" /></svg>
    </div>
  )
}

const navCls = ({ isActive }) =>
  `group flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition ${
    isActive ? 'bg-accent-soft font-semibold text-accent' : 'text-muted hover:bg-sunken hover:text-fg'
  }`

const subCls = ({ isActive }) =>
  `flex items-center gap-2 rounded-md px-2.5 py-1.5 text-xs transition ${
    isActive ? 'bg-accent-soft font-semibold text-accent' : 'text-muted hover:bg-sunken hover:text-fg'
  }`

const miniCls = ({ isActive }) =>
  `rounded-md px-2 py-1 text-xs font-semibold transition ${
    isActive ? 'bg-accent-soft text-accent' : 'text-muted hover:bg-sunken hover:text-fg'
  }`

function Count({ n }) {
  return <span className="ml-auto text-[11px] font-medium tabular-nums text-faint">{n}</span>
}

const DOT = { windows: 'var(--win)', linux: 'var(--lin)', firewall: 'var(--fw)' }
const dot = (b) => DOT[kindOf(b)]

function Sidebar({ comp }) {
  const inBox = useMatch('/c/:id/boxes/:box/*')
  const boxName = inBox?.params.box
  const inRun = useMatch('/c/:id/runs/:run/*')
  const runId = inRun?.params.run
  const [boxesOpen, setBoxesOpen] = useState(true)
  const base = `/c/${comp.id}`
  const sortedBoxes = [...comp.boxes].sort((a, b) => a.last_octet - b.last_octet)

  return (
    <aside className="flex w-full shrink-0 flex-col border-b border-edge bg-surface lg:h-full lg:w-64 lg:border-b-0 lg:border-r">
      {/* Brand + global navigation */}
      <div className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
        <Link to="/" className="flex items-center gap-2 text-fg transition hover:opacity-85" title="Active ranges">
          <Logo className="h-5 w-5" />
          <span className="text-sm font-semibold tracking-tight">tezcatlipoca</span>
        </Link>
        <Bell />
      </div>

      <div className="border-b border-line px-3 py-2.5">
        <nav className="mb-2.5 flex items-center gap-1" aria-label="Sections">
          <NavLink to="/" end className={miniCls}>Live</NavLink>
          <NavLink to="/runs" className={miniCls}>Runs</NavLink>
          <NavLink to="/comps" className={miniCls}>Comps</NavLink>
        </nav>
        <CompSwitcher current={comp.id} />
      </div>

      {runId ? (
        <nav className="min-h-0 flex-1 space-y-1 overflow-auto p-3" aria-label="Run">
          <Link to={base} className="mb-2 flex items-center gap-1.5 px-2.5 py-1 text-xs font-medium text-muted transition hover:text-accent">
            <Icon name="back" className="h-3.5 w-3.5" /> {comp.name}
          </Link>
          <div className="truncate px-2.5 pb-1.5 font-mono text-xs font-semibold text-fg" title={runId}>{runId}</div>
          <NavLink end to={`${base}/runs/${runId}`} className={navCls}><Icon name="overview" />Overview</NavLink>
          <NavLink to={`${base}/runs/${runId}/teams`} className={navCls}><Icon name="boxes" />Teams</NavLink>
          <NavLink to={`${base}/runs/${runId}/infrastructure`} className={navCls}><Icon name="cpu" />Infrastructure</NavLink>
          <NavLink to={`${base}/runs/${runId}/evidence`} className={navCls}><Icon name="packet" />Evidence</NavLink>
        </nav>
      ) : (
        /* Persistent competition tree: sibling boxes and sections stay 1 click away even while editing a box. */
        <nav className="min-h-0 flex-1 space-y-1 overflow-auto overscroll-contain p-3" aria-label="Competition">
          <NavLink end to={base} className={navCls}><Icon name="overview" />Overview</NavLink>
          <NavLink to={`${base}/boxes`} end className={navCls}>
            <Icon name="boxes" />Boxes
            <span className="ml-auto flex items-center gap-1">
              <span className="text-[11px] font-medium tabular-nums text-faint">{comp.boxes.length}</span>
              <button type="button" onClick={(e) => { e.preventDefault(); setBoxesOpen(!boxesOpen) }} aria-label={boxesOpen ? 'Collapse boxes' : 'Expand boxes'}
                className="rounded p-0.5 text-faint hover:text-fg">
                <Icon name="chevron" className={`h-3.5 w-3.5 transition ${boxesOpen ? 'rotate-90' : ''}`} />
              </button>
            </span>
          </NavLink>
          {(boxesOpen || boxName) && (
            <div className="ml-3.5 space-y-0.5 border-l border-line py-0.5 pl-2.5">
              {sortedBoxes.map((b) => {
                const isCurrent = b.name === boxName
                return (
                  <div key={b.name}>
                    <NavLink end to={`${base}/boxes/${b.name}`}
                      className={({ isActive }) => `flex items-center gap-2 rounded-md px-2.5 py-1.5 font-mono text-xs transition ${
                        isActive || isCurrent ? 'bg-sunken font-semibold text-fg' : 'text-muted hover:bg-sunken/60 hover:text-fg'
                      }`}>
                      <span className="h-1.5 w-1.5 shrink-0 rounded-full" style={{ background: dot(b) }} />
                      <span className="min-w-0 truncate">{b.name}</span>
                      <span className="ml-auto text-[10px] text-faint">.{b.last_octet}</span>
                    </NavLink>
                    {isCurrent && !b.unmanaged && (
                      <div className="ml-3 mt-0.5 space-y-0.5 border-l border-line pl-2">
                        <NavLink end to={`${base}/boxes/${b.name}`} className={subCls}><Icon name="box" className="h-3.5 w-3.5" />Summary</NavLink>
                        <NavLink to={`${base}/boxes/${b.name}/services`} className={subCls}><Icon name="service" className="h-3.5 w-3.5" />Services<Count n={(comp.box_services[b.name] || []).length} /></NavLink>
                        <NavLink to={`${base}/boxes/${b.name}/misconfigs`} className={subCls}><Icon name="shield" className="h-3.5 w-3.5" />Misconfigs<Count n={(comp.box_vulns[b.name] || []).length} /></NavLink>
                      </div>
                    )}
                  </div>
                )
              })}
              {!comp.boxes.length && <Link to={`${base}/boxes`} className="block px-2.5 py-1 text-xs text-faint hover:text-accent">+ add the first box</Link>}
            </div>
          )}
          <NavLink to={`${base}/injects`} className={navCls}><Icon name="injects" />Injects<Count n={comp.injects} /></NavLink>
          <NavLink to={`${base}/packet`} className={navCls}><Icon name="packet" />Packet</NavLink>
        </nav>
      )}

      <div className="hidden border-t border-line px-4 py-2.5 lg:block">
        <span className="block truncate font-mono text-[11px] text-faint" title={`competitions/${comp.id}/`}>competitions/{comp.id}/</span>
      </div>
    </aside>
  )
}

export default function CompLayout() {
  const { id } = useParams()
  const [comp, setComp] = useState(null)
  const [err, setErr] = useState(null)
  const reload = useCallback(() => api.comp(id).then(setComp).catch(setErr), [id])
  useEffect(() => { setComp(null); setErr(null); reload() }, [reload])
  useEffect(() => { document.title = comp ? `${comp.name} · tezcatlipoca` : 'tezcatlipoca' }, [comp])

  if (err) return <main className="range-container"><TopNav /><ErrorBanner error={err} /><Link className="text-accent hover:underline" to="/comps">← All competitions</Link></main>
  if (!comp) return <div className="flex h-screen items-center justify-center"><Spinner /></div>

  return (
    <CompCtx.Provider value={{ comp, reload, setComp }}>
      <div className="flex min-h-screen flex-col lg:h-screen lg:flex-row">
        <Sidebar comp={comp} />
        <main className="min-w-0 flex-1 overflow-auto p-5 lg:px-8 lg:py-6">
          <div className="mx-auto max-w-[1260px]">
            <Outlet />
          </div>
        </main>
      </div>
    </CompCtx.Provider>
  )
}
