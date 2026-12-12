import { afterEach, expect, test, vi } from 'vitest'
import { cleanup, screen } from '@testing-library/react'
import carDetail from '@/test/fixtures/car-detail.synthetic.json'
import { renderRoute, serveApi } from '@/test/renderWithRouter'

afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals() })

test('a malformed vehicle id is a 404 and never reaches the API', async () => {
  const fetch = serveApi({})
  renderRoute('/app/vehicle/abc')
  expect(await screen.findByRole('heading', { name: 'Veicolo non trovato.' })).toBeInTheDocument()
  expect(fetch).not.toHaveBeenCalled()
})

test('a missing vehicle is a 404', async () => {
  serveApi({ '/vehicles/': { status: 404, body: { detail: 'Vehicle not found' } } })
  renderRoute(`/app/vehicle/${carDetail.id}`)
  expect(await screen.findByRole('heading', { name: 'Veicolo non trovato.' })).toBeInTheDocument()
})

test('an API outage is an error the user can retry, not a missing vehicle', async () => {
  serveApi({ '/vehicles/': { status: 503, body: { detail: 'Catalog unavailable' } } })
  renderRoute(`/app/vehicle/${carDetail.id}`)
  expect(await screen.findByRole('heading', { name: 'Servizio temporaneamente non disponibile.' })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Riprova' })).toBeInTheDocument()
  expect(screen.queryByText('Veicolo non trovato.')).not.toBeInTheDocument()
})
