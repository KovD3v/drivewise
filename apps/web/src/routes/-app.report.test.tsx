import { afterEach, expect, test, vi } from 'vitest'
import { cleanup, fireEvent, screen, waitFor } from '@testing-library/react'
import guidedDecision from '@/test/fixtures/guided-decision.synthetic.json'
import type { GuidedDecisionResponse } from '@/api/drivewise'
import { loadState, saveState } from '@/lib/decision-state'
import { linkTarget, renderRoute, serveApi } from '@/test/renderWithRouter'

afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); localStorage.clear() })

const decision = guidedDecision as unknown as GuidedDecisionResponse
const winner = decision.previewRanking.groups[0]!.items[0]!
const openWinner = () => screen.findByText(`Apri la scheda ${winner.vehicle.model}`)

/** Serves the guided decisions by id; any other id is a 404 from the API. */
function serveDecisions(byId: Record<string, GuidedDecisionResponse>) {
  return serveApi({
    '/guided-decisions/': (path) => {
      const found = byId[decodeURIComponent(path.split('/').pop()!)]
      return found ? { body: found } : { status: 404, body: { detail: 'Decision not found' } }
    },
  })
}

test('?s= loads the decision from the API with no local state and re-enables both CTAs', async () => {
  const fetch = serveDecisions({ [decision.decisionId]: decision })
  renderRoute(`/app/report?s=${decision.decisionId}`)

  const open = await openWinner()
  expect(fetch).toHaveBeenCalledWith(expect.stringMatching(new RegExp(`/guided-decisions/${decision.decisionId}$`)))
  expect(loadState()).toBeNull()

  const link = open.closest('a')!
  expect(linkTarget(link)).toEqual({ path: `/app/vehicle/${winner.vehicle.id}`, search: { spec: winner.selected_spec.id, s: decision.decisionId } })
  expect(link.closest('button')).toBeNull()

  // The Advisor's per-vehicle missing factors stay visible, apart from the tradeoffs.
  expect(screen.getByText('Da verificare su questo veicolo')).toBeInTheDocument()
  expect(screen.getByText(/Dati mancanti nel catalogo: costo totale di possesso/)).toBeInTheDocument()
  expect(screen.getByText('Dati da aggiungere al tuo profilo: misure del garage.')).toBeInTheDocument()
  expect(screen.queryByText(/vehicle_dna_assessment|request\.garage/)).not.toBeInTheDocument()

  saveState({ decisionId: decision.decisionId, decisionConfidence: 50, rankingIds: [] })
  const restart = screen.getByText('Rifai la Scelta Guidata').closest('a')!
  expect(linkTarget(restart).path).toBe('/app/start')
  fireEvent.click(restart)
  await waitFor(() => expect(loadState()).toBeNull())
})

test('a new decision id clears the previous result, and its error never shows the old winner', async () => {
  const fetch = serveDecisions({ [decision.decisionId]: decision })
  const router = renderRoute(`/app/report?s=${decision.decisionId}`)
  await openWinner()

  // Same mounted report, new ?s=: the page must reset before loading the next decision.
  await router.navigate({ to: '/app/report', search: { s: 'another-decision' } })
  expect(await screen.findByRole('alert')).toHaveTextContent('Decision not found')
  expect(screen.queryByText(`Apri la scheda ${winner.vehicle.model}`)).not.toBeInTheDocument()
  expect(fetch).toHaveBeenLastCalledWith(expect.stringMatching(/\/guided-decisions\/another-decision$/))

  // Back to a working decision: the previous error must not linger.
  await router.navigate({ to: '/app/report', search: { s: decision.decisionId } })
  await openWinner()
  expect(screen.queryByRole('alert')).not.toBeInTheDocument()
})

test('without ?s= and without local state the report asks for the guided decision', async () => {
  const fetch = serveDecisions({})
  renderRoute('/app/report')
  expect(await screen.findByText('Nessun profilo decisionale attivo.')).toBeInTheDocument()
  expect(fetch).not.toHaveBeenCalled()
})

test('without ?s= the report resumes the decision saved in this browser, read from the API', async () => {
  const fetch = serveDecisions({ [decision.decisionId]: decision })
  saveState({ decisionId: decision.decisionId, decisionConfidence: 50, rankingIds: [] })
  renderRoute('/app/report')

  const open = await openWinner()
  expect(fetch).toHaveBeenCalledWith(expect.stringMatching(new RegExp(`/guided-decisions/${decision.decisionId}$`)))
  expect(linkTarget(open.closest('a')!).search).toMatchObject({ s: decision.decisionId })
})

test('with new and used groups the report opens on the stronger winner and switches condition', async () => {
  type Item = GuidedDecisionResponse['previewRanking']['groups'][number]['items'][number]
  const car = (model: string, id: string, score: number): Item => ({ ...winner, vehicle: { ...winner.vehicle, id, model }, score })
  serveDecisions({ [decision.decisionId]: {
    ...decision,
    previewRanking: { ...decision.previewRanking, groups: [
      { condition: 'new', items: [car('Nuova Uno', 'a1b2c3d4-0000-4000-8000-000000000001', 70)] },
      { condition: 'used', items: [car('Usata Due', 'a1b2c3d4-0000-4000-8000-000000000002', 85)] },
    ] },
  } })
  renderRoute(`/app/report?s=${decision.decisionId}`)

  const open = await screen.findByText('Apri la scheda Usata Due')
  // With two groups the vehicle link names the condition, so the page shows that group's entry.
  expect(linkTarget(open.closest('a')!).search).toMatchObject({ condition: 'used' })
  expect(screen.getByRole('group', { name: 'Classifica per condizione' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Usate · 85' })).toHaveAttribute('aria-pressed', 'true')

  fireEvent.click(screen.getByRole('button', { name: 'Nuove · 70' }))
  expect(await screen.findByText('Apri la scheda Nuova Uno')).toBeInTheDocument()
  expect(screen.queryByText('Apri la scheda Usata Due')).not.toBeInTheDocument()
})

test('a single condition group shows no condition switch', async () => {
  serveDecisions({ [decision.decisionId]: decision })
  renderRoute(`/app/report?s=${decision.decisionId}`)
  const open = await openWinner()
  expect(screen.queryByRole('group', { name: 'Classifica per condizione' })).not.toBeInTheDocument()
  expect(linkTarget(open.closest('a')!).search).not.toHaveProperty('condition')
})

test('a decision that ranks no vehicle shows the unavailable report, not the missing one', async () => {
  serveDecisions({ [decision.decisionId]: { ...decision, previewRanking: { ...decision.previewRanking, groups: [] } } })
  renderRoute(`/app/report?s=${decision.decisionId}`)
  expect(await screen.findByRole('alert')).toHaveTextContent('Nessun veicolo del catalogo corrisponde al profilo.')
  expect(screen.getByText('Report non disponibile')).toBeInTheDocument()
})
