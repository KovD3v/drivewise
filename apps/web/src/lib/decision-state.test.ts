import { afterEach, expect, test } from 'vitest'
import { loadState } from './decision-state'

// Literal on purpose: renaming the key would silently drop every session saved by an earlier build.
const storedByEarlierBuilds = 'drivewise_decision_state'

afterEach(() => localStorage.clear())

test('a payload stored by an older build, with the id inside its profile copy, still resumes', () => {
  localStorage.setItem(storedByEarlierBuilds, JSON.stringify({
    profile: { vehicleType: 'car', decisionId: 'decision-123' }, decisionConfidence: 61, rankingIds: ['v1', 'v2'],
  }))
  expect(loadState()).toEqual({ decisionId: 'decision-123', decisionConfidence: 61, rankingIds: ['v1', 'v2'] })
})

test('a payload without a decision id is not a session', () => {
  localStorage.setItem(storedByEarlierBuilds, JSON.stringify({ profile: { vehicleType: 'car' }, rankingIds: [] }))
  expect(loadState()).toBeNull()
})
