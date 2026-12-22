import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { Head } from 'vite-react-ssg'
import { useEffect } from 'react'
import { Loader2 } from 'lucide-react'
import { useAuth } from './hooks/useAuth'
import { trackPageview } from './lib/posthog'
import ToastContainer from './components/ToastContainer'
import ConsentBanner from './components/ConsentBanner'
import PageError from './components/PageError'
import { topics } from './data/topics'

function LoadingScreen() {
  return (
    <div className="grid min-h-dvh place-items-center bg-background">
      <Loader2 className="h-6 w-6 animate-spin text-primary" />
    </div>
  )
}

// Account settings belong to a signed-in account, so guests are sent to
// /auth; signing in there brings their chats into the account. Chat itself
// is not gated: a guest identity is provisioned silently on /chat (see
// useAuth ensureSession), so visitors get the workspace without any step.
function AccountRoute({ children }) {
  const { user, isGuest, loading } = useAuth()
  const { pathname, search } = useLocation()
  if (loading) return <LoadingScreen />
  if (!user || isGuest) return <Navigate to="/auth" state={{ from: pathname + search }} replace />
  return children
}

// $pageview on every route change (no-op unless VITE_POSTHOG_KEY is set).
function AnalyticsPageviews() {
  const location = useLocation()
  useEffect(() => {
    trackPageview()
  }, [location.pathname])
  return null
}

function RootLayout() {
  return (
    <>
      {/* Default head; per-route <Seo> overrides title/description where present. */}
      <Head>
        <title>Birr AI</title>
        <meta
          name="description"
          content="Ask the public documents of Ethiopia's financial institutions — National Bank of Ethiopia, Ethiopian Securities Exchange, Capital Market Authority and Ministry of Revenue — with direct links to the official source files."
        />
      </Head>
      <AnalyticsPageviews />
      <Outlet />
      <ToastContainer />
      <ConsentBanner />
    </>
  )
}


// Only the build has the whole library. It renders a page for each document and
// puts that document's data in the page's HTML, where useLoaderData() finds it.
const documentsAtBuild = import.meta.env.SSR && {
  getStaticPaths: async () => Object.keys((await import('library:documents')).default).map(id => `/documents/${id}`),
  loader: async ({ params }) => (await import('library:documents')).default[params.documentId] ?? null,
}

// Route table consumed by vite-react-ssg (see main.jsx). Public pages are
// prerendered to static HTML for search engines and a fast first load.
export const routes = [
  {
    element: <RootLayout />,
    errorElement: <PageError />,
    children: [
      {
        index: true,
        lazy: () => import('./pages/LandingPage.jsx'),
        entry: 'src/pages/LandingPage.jsx',
      },
      {
        path: '/auth',
        lazy: () => import('./pages/AuthPage.jsx'),
        entry: 'src/pages/AuthPage.jsx',
      },
      {
        path: '/chat',
        lazy: () => import('./pages/ChatPage.jsx'),
        entry: 'src/pages/ChatPage.jsx',
      },
      {
        path: '/chat/:sessionId',
        lazy: () => import('./pages/ChatPage.jsx'),
        entry: 'src/pages/ChatPage.jsx',
      },
      {
        path: '/documents',
        lazy: () => import('./pages/DocumentsPage.jsx'),
        entry: 'src/pages/DocumentsPage.jsx',
      },
      {
        path: '/new',
        lazy: () => import('./pages/NewPage.jsx'),
        entry: 'src/pages/NewPage.jsx',
      },
      {
        path: '/topics/:slug',
        lazy: () => import('./pages/TopicPage.jsx'),
        entry: 'src/pages/TopicPage.jsx',
        getStaticPaths: () => topics.map(({ slug }) => `/topics/${slug}`),
      },
      {
        path: '/documents/:documentId',
        lazy: () => import('./pages/DocumentDetailPage.jsx'),
        entry: 'src/pages/DocumentDetailPage.jsx',
        ...documentsAtBuild,
      },
      {
        path: '/privacy',
        lazy: () => import('./pages/PrivacyPage.jsx'),
        entry: 'src/pages/PrivacyPage.jsx',
      },
      {
        path: '/terms',
        lazy: () => import('./pages/TermsPage.jsx'),
        entry: 'src/pages/TermsPage.jsx',
      },
      {
        element: (
          <AccountRoute>
            <Outlet />
          </AccountRoute>
        ),
        children: [
          {
            path: '/account',
            lazy: () => import('./pages/AccountPage.jsx'),
            entry: 'src/pages/AccountPage.jsx',
          },
        ],
      },
      { path: '*', element: <Navigate to="/" replace /> },
    ],
  },
]
