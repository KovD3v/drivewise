import { afterEach, expect, test } from 'vitest'
import { loadState } from './decision-state'

// Literal on purpose: renaming the key would silently drop every session saved by an earlier build.
const storedByEarlierBuilds = 'drivewise_decision_state'

afterEach(() => localStorage.clear())

test('a payload stored by an older build still loads, extra fields ignored', () => {
  const profile = { vehicleType: 'car', budgetEur: 18000 }
  localStorage.setItem(storedByEarlierBuilds, JSON.stringify({
    sessionId: 'decision-123', status: 'ready', currentStep: 'report', profile, answers: {},
    profileCompletion: 80, decisionConfidence: 61, rankingIds: ['v1', 'v2'], updatedAt: 1,
  }))
  expect(loadState()).toMatchObject({ profile, decisionConfidence: 61, rankingIds: ['v1', 'v2'] })
})

test('a payload without a vehicle type is not a session', () => {
  localStorage.setItem(storedByEarlierBuilds, JSON.stringify({ profile: {}, rankingIds: [] }))
  expect(loadState()).toBeNull()
})
