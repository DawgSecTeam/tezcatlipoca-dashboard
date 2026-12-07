import { describe, expect, it } from 'vitest'
import { derivedBoxVmids, engineVmidConflict } from './deployMath'

describe('derived engine-vmid collision check', () => {
  it('derives box vmids as 200 + identifier*10 + boxIndex for the first teams identifiers', () => {
    expect(derivedBoxVmids('120,121', 2, 5)).toEqual([
      { identifier: 120, vmids: [1400, 1401, 1402, 1403, 1404] },
      { identifier: 121, vmids: [1410, 1411, 1412, 1413, 1414] },
    ])
    expect(derivedBoxVmids('120,121,122', 1, 2).map((t) => t.identifier)).toEqual([120])
    expect(derivedBoxVmids('', 2, 5)).toEqual([])
  })

  it('names the collision the arithmetic already knows', () => {
    expect(engineVmidConflict('120,121', 2, 5, '1410')).toEqual({ vmid: 1410, identifier: 121, boxIndex: 0 })
    expect(engineVmidConflict('120,121', 2, 5, '1404')).toEqual({ vmid: 1404, identifier: 120, boxIndex: 4 })
    expect(engineVmidConflict('120,121', 2, 5, '1405')).toBeNull()
    expect(engineVmidConflict('120,121', 2, 5, '')).toBeNull()
  })
})
