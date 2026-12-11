import { afterEach, expect, test, vi } from 'vitest'
import { cleanup, screen } from '@testing-library/react'
import carDetail from '@/test/fixtures/car-detail.synthetic.json'
import { linkTarget, renderRoute, serveApi } from '@/test/renderWithRouter'

afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals() })

const base = carDetail.specs[0]!
const scored = { ...base, id: 'b9b0b7c0-0000-4000-8000-000000000002', seats: 7 }
const detail = { ...carDetail, specs: [base, scored] }

const seatsShown = async () => (await screen.findAllByText('Posti')).map((label) => label.parentElement?.textContent)

test('compare shows the exact version the link names, not the default one', async () => {
  serveApi({ '/vehicles/': { body: detail }, '/vehicles': { body: [] } })
  renderRoute(`/app/compare?vehicle=${carDetail.id}&spec=${scored.id}`)
  expect(await seatsShown()).toEqual(['Posti7'])
})

test.each([
  ['an unknown version', `vehicle=${carDetail.id}&spec=missing-spec`],
  ['a malformed id', 'vehicle=abc'],
])('%s is a 404, never a silent switch', async (_case, search) => {
  serveApi({ '/vehicles/': { body: detail }, '/vehicles': { body: [] } })
  renderRoute(`/app/compare?${search}`)
  expect(await screen.findByText('Veicolo o versione non trovati nel catalogo DriveWise.')).toBeInTheDocument()
  expect(screen.queryByText('Posti')).not.toBeInTheDocument()
  expect(linkTarget(screen.getByText('Torna alla Scelta Guidata').closest('a')!).path).toBe('/app/start')
})

test('a catalogue failure says so and leads back to the guided decision', async () => {
  serveApi({ '/vehicles/': { status: 500, body: { detail: 'Catalogue down' } } })
  renderRoute(`/app/compare?vehicle=${carDetail.id}`)
  expect(await screen.findByRole('alert')).toBeInTheDocument()
  expect(screen.getByText('Confronto non disponibile.')).toBeInTheDocument()
  expect(linkTarget(screen.getByText('Torna alla Scelta Guidata').closest('a')!).path).toBe('/app/start')
})
