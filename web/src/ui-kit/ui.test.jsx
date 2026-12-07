import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { ThemeToggle, applyTheme, getThemePref, initTheme } from './ui'
import MarkdownView from './MarkdownView'

beforeEach(() => {
  localStorage.clear()
  document.documentElement.removeAttribute('data-theme')
  document.documentElement.removeAttribute('data-theme-pref')
})
afterEach(cleanup)

describe('ThemeToggle (system / light / dark)', () => {
  it('cycles system -> light -> dark -> system and persists preference', () => {
    initTheme()
    expect(getThemePref()).toBe('system')
    render(<ThemeToggle />)
    const btn = screen.getByRole('button', { name: /Theme: System/ })
    fireEvent.click(btn)
    expect(getThemePref()).toBe('light')
    expect(localStorage.getItem('tez-theme')).toBe('light')
    expect(document.documentElement.dataset.theme).toBe('light')

    fireEvent.click(screen.getByRole('button', { name: /Theme: Light/ }))
    expect(getThemePref()).toBe('dark')
    expect(localStorage.getItem('tez-theme')).toBe('dark')
    expect(document.documentElement.dataset.theme).toBe('dark')

    fireEvent.click(screen.getByRole('button', { name: /Theme: Dark/ }))
    expect(getThemePref()).toBe('system')
    expect(localStorage.getItem('tez-theme')).toBeNull()
  })

  it('normalizes invalid stored values to system', () => {
    localStorage.setItem('tez-theme', 'bogus')
    expect(getThemePref()).toBe('system')
    applyTheme('bogus')
    expect(document.documentElement.dataset.themePref).toBe('system')
  })
})

describe('MarkdownView', () => {
  it('renders GFM tables and strips raw HTML safely', () => {
    const { container } = render(
      <MarkdownView>{'# Packet\n\n<script>window.__xss=1</script><img src=x onerror=alert(1)>\n\n| A | B |\n| - | - |\n| 1 | 2 |'}</MarkdownView>,
    )
    expect(container.querySelector('h1')?.textContent).toBe('Packet')
    expect(container.querySelector('table')).toBeTruthy()
    expect(container.querySelector('script')).toBeNull()
    expect(container.querySelector('img')).toBeNull()
  })
})
