import { Link, NavLink } from 'react-router-dom'
import { ThemeToggle } from '../ui-kit/ui'
import { Icon, Logo } from '../ui-kit/kit'
import Bell from './Bell'
import { useAuth } from './TokenGate'

export const NAV_ITEMS = [
  ['/', 'Live', true],
  ['/deploy', 'Deploy', false],
  ['/runs', 'Runs', false],
  ['/comps', 'Comps', false],
]

const miniCls = ({ isActive }) =>
  `rounded-full px-2.5 py-1 text-xs font-semibold transition ${
    isActive ? 'bg-accent-soft text-accent' : 'text-muted hover:bg-sunken hover:text-fg'
  }`

export default function WorkspaceShell({ header, nav, footer, children }) {
  const { openTokenDialog } = useAuth()
  return (
    <div className="flex min-h-screen flex-col lg:h-screen lg:flex-row">
      <aside className="flex w-full shrink-0 flex-col border-b border-edge bg-surface lg:h-full lg:w-64 lg:border-b-0 lg:border-r">
        <div className="flex items-center justify-between gap-2 border-b border-line px-4 py-3">
          <Link to="/" className="flex items-center gap-2 text-fg transition hover:opacity-85" title="Active ranges">
            <Logo className="h-5 w-5" />
            <span className="text-sm font-semibold tracking-tight">tezcatlipoca</span>
          </Link>
          <div className="flex items-center gap-0.5">
            {openTokenDialog && (
              <button type="button" onClick={openTokenDialog} title="API token" aria-label="API token"
                className="btn btn-ghost h-8 w-8 !p-0 text-muted hover:text-fg">
                <Icon name="gear" className="h-4 w-4" />
              </button>
            )}
            <ThemeToggle className="h-8 w-8" />
            <Bell />
          </div>
        </div>

        <div className="border-b border-line px-3 py-2.5">
          <nav className="mb-2.5 flex flex-wrap items-center gap-1" aria-label="Sections">
            {NAV_ITEMS.map(([to, label, end]) => (
              <NavLink key={to} to={to} end={end} className={miniCls}>{label}</NavLink>
            ))}
          </nav>
          {header}
        </div>

        {nav}

        {footer && (
          <div className="hidden border-t border-line px-4 py-2.5 lg:block">
            {footer}
          </div>
        )}
      </aside>

      {children}
    </div>
  )
}
