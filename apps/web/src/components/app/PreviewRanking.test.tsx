import { afterEach, expect, test, vi } from 'vitest'
import { cleanup, screen } from '@testing-library/react'
import fixture from '@/test/fixtures/guided-decision.synthetic.json'
import type { GuidedDecisionResponse } from '@/api/drivewise'
import { guidedRanking } from '@/lib/decision-engine'
import { renderWithRouter } from '@/test/renderWithRouter'
import { PreviewRanking } from './PreviewRanking'

afterEach(() => { cleanup(); vi.restoreAllMocks() })

test('one vehicle ranked at two versions shows two cards with distinct keys', () => {
  const decision = fixture as unknown as GuidedDecisionResponse
  const template = decision.previewRanking.groups[0]!.items[0]!
  const at = (specId: string, score: number) => ({ ...template, selected_spec: { ...template.selected_spec, id: specId }, score })
  const ranking = guidedRanking({ ...decision, garageCompatibility: [], previewRanking: { ...decision.previewRanking, groups: [
    { condition: 'new', items: [at('spec-a', 80)] },
    { condition: 'used', items: [at('spec-b', 75)] },
  ] } })
  const consoleError = vi.spyOn(console, 'error')

  renderWithRouter(<PreviewRanking ranking={ranking} />)

  expect(screen.getAllByRole('listitem')).toHaveLength(2)
  expect(consoleError.mock.calls.flat().join(' ')).not.toContain('same key')
})
