import { NavLink } from 'react-router-dom'
import { Logo } from './kit'
import Bell from './Bell'

const tab = ({ isActive }) =>
  `rounded-full px-3 py-1.5 text-sm font-medium transition ${
    isActive
      ? 'bg-accent-soft font-semibold text-accent'
      : 'text-muted hover:bg-sunken hover:text-fg'
  }`

// Unified compact top navigation bar for standalone pages. Keeps vertical footprint tight
// so operational content sits immediately above the fold.
export default function TopNav({ actions }) {
  return (
    <header className="mb-4 flex flex-wrap items-center justify-between gap-3 border-b border-line pb-3">
      <div className="flex items-center gap-4">
        <NavLink to="/" className="flex items-center gap-2 text-fg transition hover:opacity-85">
          <Logo className="h-6 w-6" />
          <span className="text-sm font-semibold tracking-tight">tezcatlipoca</span>
        </NavLink>
        <span className="hidden h-4 w-px bg-line sm:block" aria-hidden="true" />
        <nav className="flex items-center gap-1" aria-label="Sections">
          <NavLink to="/" end className={tab}>Live</NavLink>
          <NavLink to="/deploy" className={tab}>Deploy</NavLink>
          <NavLink to="/runs" className={tab}>Runs</NavLink>
          <NavLink to="/comps" className={tab}>Comps</NavLink>
        </nav>
      </div>
      <div className="ml-auto flex items-center gap-2.5">
        {actions}
        <Bell />
      </div>
    </header>
  )
}
