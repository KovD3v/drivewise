import { ReactElement } from 'react'
import { render, RenderOptions } from '@testing-library/react'
import { createMemoryHistory, createRouter, RouterContextProvider, RouterProvider } from '@tanstack/react-router'
import { vi } from 'vitest'

import { getRouter } from '../router'
import { routeTree } from '../routeTree.gen'

export function renderWithRouter(
  ui: ReactElement,
  options?: Omit<RenderOptions, 'wrapper'>,
) {
  return render(
    <RouterContextProvider router={getRouter()}>{ui}</RouterContextProvider>,
    options,
  )
}

/** Renders the real app at `path`, with its loaders, search validation and not-found pages. */
export function renderRoute(path: string) {
  // jsdom has neither: framer-motion's whileInView needs the observer, route changes call scrollTo.
  vi.stubGlobal('IntersectionObserver', class { observe() {} unobserve() {} disconnect() {} takeRecords() { return [] } })
  vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
  const router = createRouter({ routeTree, history: createMemoryHistory({ initialEntries: [path] }) })
  render(<RouterProvider router={router} />)
  return router
}

type Reply = { status?: number; body: unknown }

/** Stubs fetch with one reply per API path. A key ending in `/` matches every path under it; anything unmatched is a 404. */
export function serveApi(routes: Record<string, Reply | ((path: string, init?: RequestInit) => Reply)>) {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    const path = new URL(url, 'http://test').pathname
    const match = Object.keys(routes).find((key) => path === key || (key.endsWith('/') && path.startsWith(key)))
    const route = match ? routes[match]! : { status: 404, body: { detail: 'Not found' } }
    const { status = 200, body } = typeof route === 'function' ? route(path, init) : route
    return { ok: status < 400, status, json: async () => body }
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

/** The path and search of a rendered link, read the way the browser would follow it. */
export function linkTarget(link: HTMLElement) {
  const url = new URL(link.getAttribute('href')!, 'http://test')
  return { path: url.pathname, search: Object.fromEntries(url.searchParams) }
}
