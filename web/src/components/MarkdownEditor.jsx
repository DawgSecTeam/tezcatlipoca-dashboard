import { useMemo, useRef, useState } from 'react'
import { SegmentedControl } from '../ui-kit/ui'
import MarkdownView from '../ui-kit/MarkdownView'

function wrap(el, before, after = before, placeholder = '') {
  const { selectionStart: s, selectionEnd: e, value } = el
  const inner = value.slice(s, e) || placeholder
  const next = value.slice(0, s) + before + inner + after + value.slice(e)
  return { next, sel: [s + before.length, s + before.length + inner.length] }
}

function prefixLines(el, prefix) {
  const { selectionStart: s, selectionEnd: e, value } = el
  const start = value.lastIndexOf('\n', s - 1) + 1
  const block = value.slice(start, e).split('\n').map((l) => prefix + l).join('\n')
  return { next: value.slice(0, start) + block + value.slice(e), sel: [start, start + block.length] }
}

const TOOLS = [
  ['B', 'Bold', (el) => wrap(el, '**', '**', 'bold'), 'font-bold', 'b'],
  ['I', 'Italic', (el) => wrap(el, '_', '_', 'italic'), 'italic', 'i'],
  ['H', 'Heading', (el) => prefixLines(el, '## '), 'font-semibold'],
  ['•', 'Bulleted list', (el) => prefixLines(el, '- ')],
  ['1.', 'Numbered list', (el) => prefixLines(el, '1. '), 'text-[11px]'],
  ['❝', 'Quote', (el) => prefixLines(el, '> ')],
  ['</>', 'Code', (el) => wrap(el, '`', '`', 'code'), 'font-mono text-[11px]'],
  ['↗', 'Link', (el) => wrap(el, '[', '](https://)', 'text'), '', 'k'],
]

export default function MarkdownEditor({ value, onChange, minHeight = 420, placeholder = 'Start writing…' }) {
  const [mode, setMode] = useState('split')
  const ta = useRef()
  const words = useMemo(() => (value || '').trim().split(/\s+/).filter(Boolean).length, [value])

  const apply = (fn) => {
    const el = ta.current
    if (!el) return
    const { next, sel } = fn(el)
    onChange(next)
    requestAnimationFrame(() => { el.focus(); el.setSelectionRange(...sel) })
  }
  const onKeyDown = (e) => {
    if (!(e.metaKey || e.ctrlKey)) return
    const tool = TOOLS.find((t) => t[4] && t[4] === e.key.toLowerCase())
    if (tool) { e.preventDefault(); apply(tool[2]) }
  }

  return (
    <div className="panel overflow-hidden">
      <div className="flex flex-wrap items-center gap-3 border-b border-line bg-sunken/30 px-4 py-2.5">
        <SegmentedControl
          aria-label="Editor view"
          value={mode}
          onChange={setMode}
          options={[['edit', 'Write'], ['split', 'Split'], ['preview', 'Preview']]}
        />
        {mode !== 'preview' && (
          <div className="flex items-center gap-0.5" role="toolbar" aria-label="Formatting">
            {TOOLS.map(([glyph, label, fn, cls = '', key]) => (
              <button key={label} type="button" onClick={() => apply(fn)} title={key ? `${label} (Ctrl/⌘ ${key.toUpperCase()})` : label} aria-label={label}
                className={`grid h-7 min-w-7 place-items-center rounded-md px-1.5 text-xs text-muted transition hover:bg-sunken hover:text-fg ${cls}`}>{glyph}</button>
            ))}
          </div>
        )}
        <span className="ml-auto text-[11px] tabular-nums text-faint">{words} word{words === 1 ? '' : 's'}</span>
      </div>
      <div className={`grid gap-0 ${mode === 'split' ? 'grid-cols-1 divide-y divide-line md:grid-cols-2 md:divide-x md:divide-y-0' : 'grid-cols-1'}`} style={{ minHeight }}>
        {mode !== 'preview' && (
          <textarea ref={ta} value={value} onChange={(e) => onChange(e.target.value)} onKeyDown={onKeyDown} spellCheck placeholder={placeholder}
            className="h-full w-full resize-none bg-sunken/35 p-5 font-mono text-[13px] leading-relaxed text-fg placeholder:text-faint focus:bg-surface focus:outline-none" style={{ minHeight }} />
        )}
        {mode !== 'edit' && (
          <div className="overflow-auto p-5">
            {value?.trim()
              ? <MarkdownView>{value}</MarkdownView>
              : <p className="text-sm text-faint">Nothing to preview yet.</p>}
          </div>
        )}
      </div>
    </div>
  )
}
