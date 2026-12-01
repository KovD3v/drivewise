import { afterEach, expect, test, vi } from 'vitest'
import { cleanup, screen } from '@testing-library/react'
import { renderRoute } from '@/test/renderWithRouter'

afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals() })

test('an unknown address shows the not found page with navigation links', async () => {
  renderRoute('/pagina-che-non-esiste')
  expect(await screen.findByRole('heading', { name: 'Pagina non trovata' })).toBeVisible()
  expect(screen.getByText(/non esiste o è stata spostata/i)).toBeVisible()
  expect(screen.getByRole('link', { name: 'Home' })).toHaveAttribute('href', '/')
  expect(screen.getByRole('link', { name: 'Scelta Guidata' })).toHaveAttribute('href', '/app/start')
})
