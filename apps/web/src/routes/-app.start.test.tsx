import { afterEach, expect, test, vi } from 'vitest'
import { cleanup, fireEvent, screen, waitFor } from '@testing-library/react'
import { renderRoute, serveApi } from '@/test/renderWithRouter'

afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals() })

const location = (router: ReturnType<typeof renderRoute>) => ({ path: router.state.location.pathname, search: router.state.location.search })

test.each([['Moto', 'motorcycle'], ['Scooter', 'scooter']])('choosing %s opens the catalogue without a score', async (label, type) => {
  serveApi({ '/vehicles': { body: [] } })
  const router = renderRoute('/app/start')
  fireEvent.click(await screen.findByRole('button', { name: label }))
  await waitFor(() => expect(location(router)).toEqual({ path: '/app/catalog', search: { type } }))
})

test('choosing a car starts the guided decision', async () => {
  const fetch = serveApi({})
  const router = renderRoute('/app/start')
  fireEvent.click(await screen.findByRole('button', { name: 'Auto' }))
  expect(await screen.findByRole('button', { name: 'Hatchback' })).toBeInTheDocument()
  expect(router.state.location.pathname).toBe('/app/start')
  expect(fetch).not.toHaveBeenCalled()
})

test('the landing search in ?q= picks the vehicle type it names', async () => {
  serveApi({ '/vehicles': { body: [] } })
  const router = renderRoute('/app/start?q=cerco%20uno%20scooter')
  await waitFor(() => expect(location(router)).toEqual({ path: '/app/catalog', search: { type: 'scooter' } }))
})
