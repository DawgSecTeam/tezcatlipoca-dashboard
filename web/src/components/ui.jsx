import { useEffect, useId } from 'react'

export function Button({ variant = 'default', className = '', ...props }) {
  const v = { default: '', primary: 'btn-primary', danger: 'btn-danger', ghost: 'btn-ghost' }[variant]
  return <button className={`btn ${v} ${className}`} {...props} />
}

export function SearchInput({ value, onChange, placeholder = 'Search…', autoFocus, className = '', inputRef, hotkey }) {
  return (
    <div className={`relative ${className}`}>
      <svg className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-faint" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
        <circle cx="8.5" cy="8.5" r="5.5" />
        <path d="M13 13l4 4" strokeLinecap="round" />
      </svg>
      <input ref={inputRef} autoFocus={autoFocus} value={value} onChange={(e) => onChange(e.target.value)} placeholder={placeholder}
        onKeyDown={(e) => { if (e.key === 'Escape' && value) { e.preventDefault(); onChange('') } }}
        className="field pl-9 pr-9" />
      {value
        ? <button type="button" onClick={() => onChange('')} className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded px-1 text-faint hover:text-fg" aria-label="Clear">✕</button>
        : hotkey && <kbd className="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2">{hotkey}</kbd>}
    </div>
  )
}

export function Field({ label, children, hint }) {
  return (
    <label className="block">
      <span className="label">{label}</span>
      {children}
      {hint && <span className="mt-1 block text-xs leading-relaxed text-faint">{hint}</span>}
    </label>
  )
}

export const inputCls = 'field'

export function Card({ className = '', ...props }) {
  return <div className={`panel ${className}`} {...props} />
}

export function ErrorBanner({ error, onClose, onRetry }) {
  if (!error) return null
  return (
    <div role="alert" className="mb-4 flex items-start justify-between gap-3 rounded-xl border border-danger/25 bg-danger-soft px-4 py-2.5 text-sm text-danger">
      <span className="whitespace-pre-wrap">{String(error.message || error)}</span>
      <span className="flex shrink-0 items-center gap-2">
        {onRetry && <button type="button" onClick={onRetry} className="chip bg-surface px-2.5 py-1 text-xs font-semibold text-danger transition hover:opacity-80">Retry</button>}
        {onClose && <button type="button" onClick={onClose} aria-label="Dismiss error" className="opacity-70 hover:opacity-100">✕</button>}
      </span>
    </div>
  )
}

export function Modal({ open, onClose, title, children, wide }) {
  const titleId = useId()
  useEffect(() => {
    if (!open) return
    const onKey = (e) => e.key === 'Escape' && !e.defaultPrevented && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, onClose])
  if (!open) return null
  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto overscroll-contain bg-fg/25 p-4 pt-[8vh] backdrop-blur-[2px] dark:bg-black/55"
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div
        className={`panel rise w-full shadow-lg ${wide ? 'max-w-3xl' : 'max-w-md'}`}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}>
        <div className="flex items-center justify-between border-b border-line px-5 py-3.5">
          <h2 id={titleId} className="display text-xl">{title}</h2>
          <button type="button" onClick={onClose} title="Close" className="btn btn-ghost h-8 w-8 !p-0 text-faint">✕</button>
        </div>
        <div className="p-5">{children}</div>
      </div>
    </div>
  )
}

export function PlatformBadge({ platform }) {
  const c = platform === 'windows' ? 'var(--win)' : platform === 'linux' ? 'var(--lin)'
    : platform === 'firewall' ? 'var(--fw)' : 'var(--muted)'
  return (
    <span className="chip gap-1.5 border border-line bg-sunken text-muted">
      <span className="h-1.5 w-1.5 rounded-full" style={{ background: c }} />{platform}
    </span>
  )
}

export function Spinner() {
  return <div className="h-4 w-4 animate-spin rounded-full border-2 border-line border-t-accent" />
}

// ── theme ────────────────────────────────────────────────────────────────────────────────

// Follows the OS preference and reacts live to system theme changes.
function systemTheme() {
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}
let themeBound = false
export function initTheme() {
  document.documentElement.dataset.theme = systemTheme()
  if (!themeBound && window.matchMedia) {
    themeBound = true
    window.matchMedia('(prefers-color-scheme: dark)').addEventListener?.('change', () => {
      document.documentElement.dataset.theme = systemTheme()
    })
  }
}
