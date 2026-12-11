import { afterEach, expect, test, vi } from 'vitest'
import { cleanup, fireEvent, screen, waitFor } from '@testing-library/react'
import carDetail from '@/test/fixtures/car-detail.synthetic.json'
import type { GuidedDecisionResponse } from '@/api/drivewise'
import guidedDecision from '@/test/fixtures/guided-decision.synthetic.json'
import { linkTarget, renderRoute, serveApi } from '@/test/renderWithRouter'

const base = carDetail.specs[0]!
const other = { ...base, id: 'b9b0b7c0-0000-4000-8000-000000000002', seats: 7 }
const detail = { ...carDetail, specs: [base, other] }
const decision = guidedDecision as unknown as GuidedDecisionResponse
const noAnalysis = { estimated_costs: { market_reference_price_eur: null }, red_flags: [], checklist: [], warnings: [], assumptions: [], missing_data: [] }

afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals() })

const compareLink = async () => linkTarget((await screen.findByText('Confronta')).closest('a')!)

test('the version the link names is the one shown, compared and analysed', async () => {
  const fetch = serveApi({ '/vehicles/': { body: detail }, '/advisor/model-analysis': { body: noAnalysis } })
  renderRoute(`/app/vehicle/${carDetail.id}?spec=${other.id}`)

  fireEvent.click(await screen.findByText('Tutte le specifiche disponibili'))
  // The spec table shows the named version's 7 seats, not the default version's 5.
  const seats = (await screen.findAllByText('Posti')).map((label) => label.parentElement?.textContent)
  expect(seats).toContain('Posti7')
  expect(seats).not.toContain('Posti5')

  expect(await compareLink()).toEqual({ path: '/app/compare', search: { vehicle: carDetail.id, spec: other.id } })

  fireEvent.click(screen.getByRole('button', { name: 'Quanto costa?' }))
  await waitFor(() => expect(fetch).toHaveBeenCalledWith(expect.stringMatching(/\/advisor\/model-analysis$/), expect.anything()))
  const [, init] = fetch.mock.calls.find(([url]) => url.endsWith('/advisor/model-analysis'))!
  expect(JSON.parse(String(init!.body))).toMatchObject({ vehicle_id: carDetail.id, spec_id: other.id })
})

test('an unknown version falls back to the default one, and the compare link names it', async () => {
  serveApi({ '/vehicles/': { body: detail } })
  renderRoute(`/app/vehicle/${carDetail.id}?spec=not-a-version`)
  expect(await compareLink()).toEqual({ path: '/app/compare', search: { vehicle: carDetail.id, spec: base.id } })
})

test('the guided decision garage verdict for the shown version replaces the empty garage form', async () => {
  const response: GuidedDecisionResponse = {
    ...decision,
    garageCompatibility: [
      { vehicleId: carDetail.id, specId: other.id, status: 'comfortable', message: 'Altra versione.', margins: null, missingData: [], evaluationVersion: 'garage-fit-v1' },
      { vehicleId: carDetail.id, specId: base.id, status: 'incompatible', message: 'Il veicolo non è geometricamente compatibile con il garage.',
        margins: { lengthMm: -40, widthMm: 620, heightMm: null, doorWidthMm: null, doorHeightMm: null }, missingData: ['garage.door_width_mm'], evaluationVersion: 'garage-fit-v1' },
    ],
  }
  serveApi({ '/vehicles/': { body: detail }, '/guided-decisions/': { body: response } })
  renderRoute(`/app/vehicle/${carDetail.id}?s=decision-with-garage`)

  expect(await screen.findByText('Non entra nel tuo garage')).toBeInTheDocument()
  expect(screen.getByText(/Il veicolo non è geometricamente compatibile con il garage\./)).toBeInTheDocument()
  expect(screen.getByText('mancano 4 cm')).toBeInTheDocument()
  expect(screen.getByText('62 cm di margine')).toBeInTheDocument()
  expect(screen.getByText('Mancano: larghezza della porta del garage.')).toBeInTheDocument()
  expect(screen.queryByText(/Indica le dimensioni del tuo garage/)).not.toBeInTheDocument()
  expect(screen.queryByText('Altra versione.')).not.toBeInTheDocument()
})

test('the condition the report link names picks that group entry when the version ranks new and used', async () => {
  const template = decision.previewRanking.groups[0]!.items[0]!
  const entry = (reason: string, score: number) => ({
    ...template, vehicle: { ...template.vehicle, id: carDetail.id }, selected_spec: { ...template.selected_spec, id: base.id }, score,
    positive_factors: [{ ...template.positive_factors[0]!, message: reason }],
  })
  const response: GuidedDecisionResponse = { ...decision, garageCompatibility: [], previewRanking: { ...decision.previewRanking, groups: [
    { condition: 'new', items: [entry('Motivo della versione nuova', 70)] },
    { condition: 'used', items: [entry('Motivo della versione usata', 85)] },
  ] } }
  serveApi({ '/vehicles/': { body: detail }, '/guided-decisions/': { body: response } })
  renderRoute(`/app/vehicle/${carDetail.id}?s=decision-both-groups&spec=${base.id}&condition=new`)
  expect(await screen.findByText('Motivo della versione nuova')).toBeInTheDocument()
  expect(screen.queryByText('Motivo della versione usata')).not.toBeInTheDocument()
})
