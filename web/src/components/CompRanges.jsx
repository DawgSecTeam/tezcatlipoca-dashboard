// The competition's ranges: active ranges surface immediately; retired/failed history folds
// into a disclosure so a competition with dozens of past runs does not bury the overview.
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { Card } from './ui'
import { Icon, agoMs } from './kit'
import { rangeStatus, rangeTitle, shortRangeId } from '../rangeView'

const STATE_CLS = {
  live: 'bg-accent-soft text-accent', building: 'bg-accent-soft text-accent',
  teardown_failed: 'bg-danger-soft text-danger', failed: 'bg-danger-soft text-danger',
  retired: 'bg-sunken text-muted',
}
const STATE_TEXT = {
  live: 'deployed', building: 'building', teardown_failed: 'teardown incomplete',
  failed: 'deploy failed', retired: 'retired',
}

function RangeRow({ range }) {
  return (
    <li>
      <Link to={`/ranges/${range.id}`} className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-xl border border-line bg-sunken/30 px-3.5 py-2.5 text-sm transition hover:border-accent/40 hover:bg-surface">
        <span className={`chip shrink-0 px-2 py-0.5 ${STATE_CLS[range.state] || 'bg-sunken text-muted'}`}>{STATE_TEXT[range.state] || range.state}</span>
        <span className="font-medium">{rangeTitle(range)}</span>
        <span className="font-mono text-[11px] text-faint">{shortRangeId(range)}</span>
        <span className="text-xs text-muted">{rangeStatus(range).label}</span>
        <span className="ml-auto text-xs text-faint">{range.deployed_at ? agoMs(range.deployed_at) : ''}</span>
        <Icon name="chevron" className="h-3.5 w-3.5 shrink-0 text-faint" />
      </Link>
    </li>
  )
}

export default function CompRanges({ compId }) {
  const [ranges, setRanges] = useState(null)
  useEffect(() => { api.rangeBoard().then(setRanges).catch(() => setRanges([])) }, [compId])
  const mine = (ranges || []).filter((range) => range.comp_id === compId)
  const active = mine.filter((r) => r.live || r.state === 'teardown_failed')
  const history = mine.filter((r) => !r.live && r.state !== 'teardown_failed')
  return (
    <Card className="rise p-5">
      <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2">
        <div className="flex items-baseline gap-2.5">
          <h3 className="text-sm font-semibold">Ranges</h3>
          <span className="text-xs text-muted">{ranges === null ? 'Loading…' : `${mine.length} range${mine.length === 1 ? '' : 's'} of this competition`}</span>
        </div>
        {active.length > 0 && <span className="chip bg-accent-soft text-accent">{active.length} active</span>}
      </div>
      {!mine.length
        ? <p className="text-xs text-faint">No range of this competition has been deployed through this dashboard.</p>
        : (
          <div className="space-y-3">
            {active.length > 0 && (
              <ul className="space-y-2">{active.map((range) => <RangeRow key={range.id} range={range} />)}</ul>
            )}
            {history.length > 0 && (
              <details open={!active.length && history.length <= 3}>
                <summary className="cursor-pointer text-xs font-medium text-muted hover:text-fg">
                  Past ranges ({history.length})
                </summary>
                <ul className="mt-2 space-y-1.5">{history.slice(0, 15).map((range) => <RangeRow key={range.id} range={range} />)}</ul>
                {history.length > 15 && (
                  <p className="mt-2 text-[11px] text-faint">Showing 15 most recent of {history.length} past ranges. View all in <Link to="/" className="text-accent hover:underline">Live</Link>.</p>
                )}
              </details>
            )}
          </div>
        )}
    </Card>
  )
}
