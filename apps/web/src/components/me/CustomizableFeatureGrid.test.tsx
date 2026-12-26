import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { cleanup, fireEvent, screen, waitFor } from '@testing-library/react'
import { renderWithRouter } from '@/test/renderWithRouter'
import { CustomizableFeatureGrid } from './CustomizableFeatureGrid'

beforeEach(() => { vi.stubGlobal('IntersectionObserver', class { observe() {} unobserve() {} disconnect() {} takeRecords() { return [] } }) })
afterEach(() => { cleanup(); vi.unstubAllGlobals(); localStorage.clear() })

const editGrid = () => {
  renderWithRouter(<CustomizableFeatureGrid />)
  fireEvent.click(screen.getByRole('button', { name: 'Personalizza' }))
}
const cardOrder = () =>
  screen.getAllByRole('button', { name: /^Sposta prima / }).map((b) => b.getAttribute('aria-label')!.replace('Sposta prima ', ''))

test('dashboard cards reorder from the keyboard with move buttons, disabled at the section ends', async () => {
  editGrid()
  const initial = cardOrder()
  expect(initial.slice(0, 2)).toEqual(['I miei veicoli', 'Cronologia delle scelte'])

  // The first card of a section cannot move earlier, the last cannot move later.
  expect(screen.getByRole('button', { name: 'Sposta prima I miei veicoli' })).toHaveAttribute('aria-disabled', 'true')
  expect(screen.getByRole('button', { name: 'Sposta dopo Confronti salvati' })).toHaveAttribute('aria-disabled', 'true')
  fireEvent.click(screen.getByRole('button', { name: 'Sposta dopo Confronti salvati' }))
  expect(cardOrder()).toEqual(initial)

  const later = screen.getByRole('button', { name: 'Sposta dopo I miei veicoli' })
  later.focus()
  fireEvent.click(later)
  expect(cardOrder().slice(0, 2)).toEqual(['Cronologia delle scelte', 'I miei veicoli'])
  // The moved card's button keeps the keyboard focus, so the user can press it again.
  await waitFor(() => expect(later).toHaveFocus())

  // The new order survives a reload.
  cleanup()
  editGrid()
  await waitFor(() => expect(cardOrder().slice(0, 2)).toEqual(['Cronologia delle scelte', 'I miei veicoli']))
})
