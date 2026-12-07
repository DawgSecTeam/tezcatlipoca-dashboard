import { NavLink } from 'react-router-dom'
import { ThemeToggle } from '../ui-kit/ui'
import { Icon, Logo } from '../ui-kit/kit'
import Bell from './Bell'
import { useAuth } from './TokenGate'
import { NAV_ITEMS } from './WorkspaceShell'

const tab = ({ isActive }) =>
  `rounded-full px-3 py-1.5 text-sm font-medium transition ${
    isActive
      ? 'bg-accent-soft font-semibold text-accent'
      : 'text-muted hover:bg-sunken hover:text-fg'
  }`

export default function TopNav({ actions }) {
  const { openTokenDialog } = useAuth()
  return (
    <header className="mb-4 flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
      <div className="flex items-center gap-4">
        <NavLink to="/" className="flex items-center gap-2 text-fg transition hover:opacity-85">
          <Logo className="h-6 w-6" />
          <span className="text-sm font-semibold tracking-tight">tezcatlipoca</span>
        </NavLink>
        <span className="hidden h-4 w-px bg-line sm:block" aria-hidden="true" />
        <nav className="flex items-center gap-1" aria-label="Sections">
          {NAV_ITEMS.map(([to, label, end]) => (
            <NavLink key={to} to={to} end={end} className={tab}>{label}</NavLink>
          ))}
        </nav>
      </div>
      <div className="ml-auto flex items-center gap-1.5">
        {actions}
        {openTokenDialog && (
          <button type="button" onClick={openTokenDialog} title="API token" aria-label="API token"
            className="btn btn-ghost h-9 w-9 !p-0 text-muted hover:text-fg">
            <Icon name="gear" className="h-4 w-4" />
          </button>
        )}
        <ThemeToggle />
        <Bell />
      </div>
    </header>
  )
}
