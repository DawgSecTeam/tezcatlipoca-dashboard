// The engine derives every team box's vmid as `200 + identifier*10 + boxIndex`.
export function derivedBoxVmids(identifiers, teams, boxCount) {
  const ids = String(identifiers || '').split(',').map((s) => s.trim()).filter(Boolean).map(Number)
  const n = Number(teams) || 0
  return ids.filter(Number.isFinite).slice(0, n).map((id) => ({
    identifier: id,
    vmids: Array.from({ length: Math.max(0, Number(boxCount) || 0) }, (_, i) => 200 + id * 10 + i),
  }))
}

export function engineVmidConflict(identifiers, teams, boxCount, vmid) {
  const raw = String(vmid || '').trim()
  if (!raw || !/^\d+$/.test(raw)) return null
  const v = Number(raw)
  for (const team of derivedBoxVmids(identifiers, teams, boxCount)) {
    const boxIndex = team.vmids.indexOf(v)
    if (boxIndex >= 0) return { vmid: v, identifier: team.identifier, boxIndex }
  }
  return null
}
