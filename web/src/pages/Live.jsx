import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api, onTokenChanged } from '../api'
import TopNav from '../components/Nav'
import { Button, Card, ErrorBanner, FilterPills, SearchInput } from '../components/ui'
import { EmptyState, Icon, agoMs, useSlashFocus, useTick } from '../components/kit'
import { ACTION_LABEL, stageProgress } from '../components/runui'
import { filterCounts, filterRanges, heroStatus, rangeIssues, rangeTitle, reconcileBoard, scoringChip, shortRangeId } from '../rangeView'

const DOT = { danger: 'bg-danger', active: 'animate-pulse bg-accent', ok: 'bg-accent', muted: 'bg-faint/50' }
const HERO_TEXT = { danger: 'text-danger', active: 'text-fg', ok: 'text-fg', muted: 'text-muted' }

function Progress({ run }) {
  const { total, idx, label } = stageProgress(run)
  const held = run.state === 'paused' || run.state === 'pausing'
  const queued = run.state === 'queued'
  const known = idx >= 0 && total > 0
  return (
    <div>
      <div
        role="progressbar" aria-label={label ? `progress: ${label}` : 'operation in progress'}
        aria-valuemin={1} aria-valuemax={known ? total : undefined}
        aria-valuenow={known ? Math.min(idx + 1, total) : undefined}
        className="h-2 overflow-hidden rounded-full bg-sunken">
        {known
          ? <div className={`h-full rounded-full transition-all duration-500 ${held ? 'bg-warn' : 'bg-accent'}`}
              style={{ width: `${(Math.min(idx + 1, total) / total) * 100}%` }} />
          : <div className={`h-full w-1/3 rounded-full bg-accent ${queued ? 'opacity-40' : 'animate-sweep'}`} />}
      </div>
      <p className="mt-1.5 flex min-w-0 items-center gap-2 text-xs text-muted">
        <span className="min-w-0 truncate">{queued ? 'Queued — waiting for a worker' : label || 'Working…'}</span>
        {known && !/\d+\s*\/\s*\d+/.test(label) && <span className="ml-auto shrink-0 tabular-nums text-faint">{Math.min(idx + 1, total)}/{total}</span>}
      </p>
    </div>
  )
}

const issueTo = (range, issue) => issue.run_id
  ? `/ranges/${range.id}/activity?operation=${issue.run_id}`
  : issue.kind === 'requests' ? `/ranges/${range.id}/teams` : `/ranges/${range.id}/infrastructure`

function RangeCard({ range }) {
  const hero = heroStatus(range)
  const run = hero.run
  const issues = rangeIssues(range).filter((issue) => issue.message !== hero.issue?.message)
  const scoring = hero.kind !== 'scoring' ? scoringChip(range) : null
  const others = (range.active_runs || []).slice(1)
  const base = `/ranges/${range.id}`
  const isError = hero.tone === 'danger'
  const teams = range.counts?.teams
  const boxes = range.counts?.boxes
  const unreachableHint = hero.label === 'Engine unreachable'
    ? (range.engine_ip ? `Engine at ${range.engine_ip} is not answering` : 'No engine address recorded')
    : null
  const ctaLabel = hero.issue?.run_id ? 'View log →' : hero.kind === 'attention' ? 'Review →' : 'Inspect →'

  return (
    <article className="panel tile-hover flex min-w-0 flex-col gap-3.5 p-5">
      <header className="min-w-0">
        <div className="flex items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-2">
            <span className={`h-2 w-2 shrink-0 rounded-full ${DOT[hero.tone]}`} />
            <Link to={base} className="min-w-0 truncate text-base font-semibold tracking-tight text-fg hover:text-accent" title={rangeTitle(range)}>{rangeTitle(range)}</Link>
          </div>
          <span className="chip shrink-0 border border-line bg-sunken px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-faint">
            {range.platform === 'gcp' ? 'GCP' : 'Proxmox'}
          </span>
        </div>
        <p className="mt-1 flex flex-wrap items-center gap-x-2.5 gap-y-0.5 text-xs text-faint">
          <span className="font-mono">{shortRangeId(range)}</span>
          {range.engine_ip && <span className="font-mono text-muted">{range.engine_ip}</span>}
          <span>{!range.deployed_at ? 'deploy time not recorded'
            : range.state === 'building' ? `deploy started ${agoMs(range.deployed_at)}`
              : range.deploy_failed ? `last deploy failed ${agoMs(range.deployed_at)}`
                : `deployed ${agoMs(range.deployed_at)}`}</span>
        </p>
      </header>

      <div className="min-w-0 space-y-2">
        {hero.kind === 'operation'
          ? <Link to={hero.to} className="block rounded-xl border border-line bg-sunken/60 p-3 transition hover:border-accent/40">
              <p className="mb-2 flex flex-wrap items-center gap-2 text-sm font-semibold">
                {hero.label}
                {(run.state === 'paused' || run.state === 'pausing') && <span className="chip bg-warn-soft text-warn">held</span>}
                {run.state === 'queued' && <span className="chip bg-surface text-muted">queued</span>}
              </p>
              <Progress run={run} />
            </Link>
          : <div className={`rounded-xl border px-3.5 py-3 ${isError ? 'border-danger/30 bg-danger-soft/55' : 'border-line bg-sunken/40'}`}>
              <div className="flex items-start justify-between gap-2">
                <Link to={hero.to} className={`flex min-w-0 items-center gap-2 text-sm font-semibold hover:underline ${HERO_TEXT[hero.tone]}`}>
                  {isError && <Icon name="warn" className="h-4 w-4 shrink-0" />}
                  <span className="truncate">{hero.label}</span>
                </Link>
                {isError && (
                  <Link to={hero.to} className="shrink-0 text-[11px] font-medium text-danger/90 hover:text-danger hover:underline">
                    {ctaLabel}
                  </Link>
                )}
              </div>
              {hero.detail && <p className="mt-1 text-xs text-muted">{hero.detail}</p>}
              {hero.kind === 'danger' && hero.issue?.message && (
                <p className="mt-1.5 break-words font-mono text-xs leading-relaxed text-danger/90">{hero.issue.message}</p>
              )}
              {unreachableHint && (
                <p className="mt-1 text-xs text-muted">{unreachableHint}</p>
              )}
            </div>}

        {scoring && (
          <div className="flex items-center justify-between gap-2 rounded-lg border border-line bg-sunken/30 px-3 py-1.5 text-xs">
            <span className={`flex items-center gap-1.5 font-medium ${scoring.tone === 'danger' ? 'text-danger' : 'text-fg'}`}>
              <span className={`h-1.5 w-1.5 rounded-full ${DOT[scoring.tone]}`} />
              {scoring.label}
            </span>
            {range.latest_run && (
              <span className="truncate font-mono text-[11px] text-faint" title={`Latest: ${range.latest_run.action} (${range.latest_run.state})`}>
                last: {ACTION_LABEL[range.latest_run.action] || range.latest_run.action} {range.latest_run.state}
              </span>
            )}
          </div>
        )}

        {others.map((other) => (
          <p key={other.id} className="text-xs text-muted">Also: {ACTION_LABEL[other.action] || other.action} · {other.state}</p>
        ))}

        {!!issues.length && (
          <ul className="space-y-1.5" aria-label="Needs attention">
            {issues.map((issue, index) => (
              <li key={`${issue.kind}-${index}`}>
                <Link to={issueTo(range, issue)} title={issue.message}
                  className={`flex items-start gap-2 rounded-lg border px-3 py-2 text-xs transition hover:opacity-90 ${
                    issue.kind === 'requests'
                      ? 'border-warn/30 bg-warn-soft/50 text-warn'
                      : 'border-danger/25 bg-danger-soft/40 text-danger'
                  }`}>
                  <Icon name="warn" className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  <span className="min-w-0 flex-1 break-words leading-snug">{issue.message}</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="mt-auto space-y-2.5 border-t border-line pt-3">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
          <span><b className="tabular-nums text-fg">{teams ?? '—'}</b> {teams === 1 ? 'team' : 'teams'}</span>
          <span><b className="tabular-nums text-fg">{boxes ?? '—'}</b> {boxes === 1 ? 'box' : 'boxes'}</span>
          {!!range.nodes?.length && (
            <span className="ml-auto truncate font-mono text-[11px] text-faint" title={`${range.platform === 'gcp' ? 'Zone' : 'Node'}: ${range.nodes.join(', ')}`}>
              {range.nodes.join(', ')}
            </span>
          )}
        </div>
        <div className="flex items-center gap-1.5">
          <Link to={`${base}/teams`} className="btn btn-ghost !px-2.5 !py-1.5 text-xs text-muted">Teams</Link>
          <Link to={`${base}/activity`} className="btn btn-ghost !px-2.5 !py-1.5 text-xs text-muted">Activity</Link>
          <Link to={base} className="btn btn-primary ml-auto !py-1.5 text-xs">
            Open range<Icon name="chevron" className="h-3.5 w-3.5" />
          </Link>
        </div>
      </div>
    </article>
  )
}

function RetiredList({ retired }) {
  const [q, setQ] = useState('')
  const [limit, setLimit] = useState(25)
  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase()
    if (!needle) return retired
    return retired.filter((r) => `${rangeTitle(r)} ${r.comp_id} ${shortRangeId(r)} ${r.platform || ''}`.toLowerCase().includes(needle))
  }, [retired, q])
  return (
    <details className="mt-8 rounded-2xl border border-line bg-surface">
      <summary className="flex cursor-pointer items-center justify-between px-5 py-3.5 text-sm font-medium text-muted hover:text-fg">
        <span>Retired ranges</span>
        <span className="chip bg-sunken font-mono text-xs text-faint">{retired.length}</span>
      </summary>
      <div className="border-t border-line px-5 pb-4 pt-3">
        {retired.length > 10 && (
          <SearchInput value={q} onChange={(v) => { setQ(v); setLimit(25) }} placeholder="Filter retired ranges…" className="mb-3 max-w-sm" />
        )}
        <div className="divide-y divide-line">
          {shown.slice(0, limit).map((range) => (
            <Link key={range.id} to={`/ranges/${range.id}`} className="flex flex-wrap items-center gap-x-4 gap-y-1 py-2.5 text-sm transition hover:text-accent">
              <span className="font-medium">{rangeTitle(range)}</span>
              <span className="font-mono text-xs text-faint">{shortRangeId(range)}</span>
              <span className="chip bg-sunken text-[10px] uppercase tracking-wider text-faint">{range.platform === 'gcp' ? 'GCP' : 'Proxmox'}</span>
              <span className="ml-auto text-xs text-faint">{agoMs(range.latest_run?.ended_at)}</span>
            </Link>
          ))}
          {!shown.length && <p className="py-4 text-xs text-faint">No retired ranges match “{q}”.</p>}
        </div>
        {shown.length > limit && (
          <div className="mt-3 flex items-center justify-between border-t border-line pt-3 text-xs text-faint">
            <span>Showing {limit} of {shown.length}</span>
            <Button onClick={() => setLimit((n) => n + 50)} className="!py-1 text-xs">Show more</Button>
          </div>
        )}
      </div>
    </details>
  )
}

const STANDING_STATE = { building: 'deploying', live: 'live', teardown_failed: 'teardown incomplete', failed: 'deploy failed' }

function StandingResourcesBanner({ ranges }) {
  const standing = ranges.filter((r) => r.live)
  if (!standing.length) return null
  const gcp = standing.filter((r) => r.platform === 'gcp').length
  return (
    <div role="alert" className="mb-5 rounded-2xl border border-danger/40 bg-danger-soft/50 px-4 py-3.5">
      <div className="flex items-start gap-3">
        <Icon name="warn" className="mt-0.5 h-5 w-5 shrink-0 text-danger" />
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold text-danger">
            Cloud resources remain up — {standing.length} {standing.length === 1 ? 'range is' : 'ranges are'} standing
          </p>
          <p className="mt-1 text-xs leading-relaxed text-muted">
            {gcp > 0 && (<>
              {gcp} GCP {gcp === 1 ? 'range accrues' : 'ranges accrue'} cloud charges every day {gcp === 1 ? 'it stands' : 'they stand'}
              {gcp < standing.length ? '; the Proxmox ranges hold VMs on the shared hosts' : ''}.
            </>)}
            {' '}Tear each range down when it is no longer needed — open the range and submit a destroy run; a successful destroy retires it from this board.
          </p>
          <ul className="mt-2 space-y-1">
            {standing.map((r) => (
              <li key={r.id}>
                <Link to={`/ranges/${r.id}`} className="inline-flex flex-wrap items-center gap-x-2 text-xs text-danger hover:underline">
                  <span className="font-medium">{r.name || r.comp_id}</span>
                  <span className="chip bg-surface/60 text-[10px] uppercase tracking-wider text-muted">{r.platform === 'gcp' ? 'GCP' : 'Proxmox'}</span>
                  <span className="text-muted">{STANDING_STATE[r.state] || r.state}</span>
                  <span>→ tear down</span>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  )
}

export default function Live() {
  const [ranges, setRanges] = useState(null)
  const [error, setError] = useState(null)
  const [updated, setUpdated] = useState(null)
  const [attempt, setAttempt] = useState(0)
  const [query, setQuery] = useState('')
  const [filter, setFilter] = useState('all')
  const [queue, setQueue] = useState(null)
  const search = useRef(null)
  useSlashFocus(search)
  useTick(10000)
  useEffect(() => {
    let active = true
    let busy = false
    const refresh = async () => {
      if (busy) return
      busy = true
      try {
        const data = await api.rangeBoard()
        if (active) { setRanges(data); setError(null); setUpdated(Date.now()) }
      } catch (err) { if (active) setError(err) }
      finally { busy = false }
      try {
        const rows = await api.runs()
        if (active) setQueue(rows || [])
      } catch {}
    }
    refresh()
    const timer = setInterval(refresh, 10000)
    const unwatch = onTokenChanged(refresh)
    return () => { active = false; clearInterval(timer); unwatch() }
  }, [attempt])
  useEffect(() => { document.title = 'Active ranges · tezcatlipoca' }, [])
  const board = reconcileBoard(ranges || [], queue)
  const counts = filterCounts(board)
  const visible = filterRanges(board, query, filter)
  const retired = (ranges || []).filter((range) => range.state === 'retired')

  return (
    <main className="page-shell">
      <TopNav actions={<Link to="/deploy" className="btn btn-primary"><Icon name="plus" />Deploy range</Link>} />
      <div className="rise mb-5 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="display text-3xl sm:text-4xl">Active ranges</h1>
          <p className="mt-1 text-sm text-muted">Live status, active operations, and pending attention across deployed ranges.</p>
        </div>
        {updated && (
          <p className="text-xs text-faint">
            {error ? 'Refresh failed · showing cached · ' : ''}Updated {agoMs(updated)}
          </p>
        )}
      </div>

      <ErrorBanner error={error} onRetry={() => setAttempt((n) => n + 1)} />

      <StandingResourcesBanner ranges={ranges || []} />

      <Card className="mb-5 flex flex-wrap items-center justify-between gap-3 px-3.5 py-2.5">
        <FilterPills
          aria-label="Filter ranges"
          value={filter}
          onChange={setFilter}
          options={[
            { value: 'all', label: 'All active', count: ranges ? counts.all : null },
            { value: 'attention', label: 'Needs attention', count: ranges ? counts.attention : null, tone: 'danger' },
            { value: 'operating', label: 'Operating', count: ranges ? counts.operating : null },
          ]}
        />
        <SearchInput value={query} onChange={setQuery} inputRef={search} placeholder="Search ranges, nodes, addresses…" hotkey="/" className="w-full sm:w-72" />
      </Card>

      {!ranges && !error && (
        <div className="range-board" role="status" aria-label="Loading ranges">
          {[0, 1, 2].map((i) => <div key={i} className="panel h-52 animate-pulse bg-surface/70" />)}
        </div>
      )}
      {ranges && !visible.length && (
        <Card>
          <EmptyState icon="boxes" title={counts.all ? 'No matching ranges' : 'No active ranges'}
            action={counts.all
              ? <Button onClick={() => { setQuery(''); setFilter('all') }}>Reset filters</Button>
              : <Link to="/deploy" className="btn btn-primary"><Icon name="plus" />Deploy range</Link>}>
            {counts.all ? 'Try a different search or filter.' : 'Deploy a range to begin. Past operations remain available in Runs.'}
          </EmptyState>
        </Card>
      )}
      {!!visible.length && <div className="range-board">{visible.map((range) => <RangeCard key={range.id} range={range} />)}</div>}

      <p className="mt-4 text-xs text-faint">
        Counts and placement reflect recorded workspace state; scoring state is a cached engine observation refreshed every ~15s.
      </p>

      {!!retired.length && <RetiredList retired={retired} />}
    </main>
  )
}
