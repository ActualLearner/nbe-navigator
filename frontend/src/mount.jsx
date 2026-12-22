import { createRoot } from 'react-dom/client'
import { HelmetProvider } from 'react-helmet-async'
import { createBrowserRouter, matchRoutes, RouterProvider } from 'react-router-dom'

/**
 * Render the app from scratch, for a page whose served HTML can't be hydrated.
 * Loading the route's code first lets the served HTML stay up until the swap.
 */
export async function mount(root, routes) {
  const matches = matchRoutes(routes, window.location) ?? []
  await Promise.all(matches.map(async ({ route }) => {
    if (route.lazy) Object.assign(route, await route.lazy(), { lazy: undefined })
  }))
  createRoot(root).render(
    <HelmetProvider>
      <RouterProvider router={createBrowserRouter(routes)} />
    </HelmetProvider>,
  )
}
