// The verdict is the rehearsal's outcome; the exit code is not. A scrim that scored 0 used to
// appear only as `succeeded rc 0`, so the list's new column is tested on what a reader sees.
import { cleanup, render, screen } from '@testing-library/react'
import { afterEach, expect, it } from 'vitest'
import { VerdictCell } from './Runs'

afterEach(cleanup)

it('shows a failing verdict with its score, not just the exit code', () => {
  render(<table><tbody><tr><VerdictCell r={{ verdict: 'NO INTERACTION', score: null }} /></tr></tbody></table>)
  expect(screen.getByText('NO INTERACTION')).toBeTruthy()
})

it('shows a green verdict with its interaction score', () => {
  render(<table><tbody><tr><VerdictCell r={{ verdict: 'GREEN', score: 128 }} /></tr></tbody></table>)
  expect(screen.getByText('GREEN · 128')).toBeTruthy()
})

it('renders a dash for a run that never had a scrim', () => {
  render(<table><tbody><tr><VerdictCell r={{}} /></tr></tbody></table>)
  expect(screen.getByText('—')).toBeTruthy()
})
