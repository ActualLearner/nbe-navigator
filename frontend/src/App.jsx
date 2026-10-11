import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { Head } from 'vite-react-ssg'
import { useEffect } from 'react'
import { Loader2 } from 'lucide-react'
import { useAuth } from './hooks/useAuth'
import { trackPageview } from './lib/posthog'
import { ToastProvider } from './context/ToastContext'
import ToastContainer from './components/ToastContainer'
import ConsentBanner from './components/ConsentBanner'

import { documentPaths } from './data/documents'
import AccountPage from './pages/AccountPage'
import AuthPage from './pages/AuthPage'
import ChatPage from './pages/ChatPage'
import DocumentDetailPage from './pages/DocumentDetailPage'
import DocumentsPage from './pages/DocumentsPage'
import LandingPage from './pages/LandingPage'
import PrivacyPage from './pages/PrivacyPage'
import TermsPage from './pages/TermsPage'

function LoadingScreen() {
  return (
    <div className="grid min-h-dvh place-items-center bg-background">
      <Loader2 className="h-6 w-6 animate-spin text-primary" />
    </div>
  )
}

function PrivateRoute({ children }) {
  const { user, loading } = useAuth()
  if (loading) return <LoadingScreen />
  return user ? children : <Navigate to="/auth" replace />
}

// Account settings manage the real (email/password) identity, so anonymous
// sessions are bounced to /auth — where signing up converts their session
// in place and preserves their chat history. Chat itself is NOT gated: the
// default identity is anonymous, provisioned silently on /chat (see useAuth
// ensureSession), so visitors get the workspace without any auth step.
function AccountRoute({ children }) {
  const { user, loading } = useAuth()
  if (loading) return <LoadingScreen />
  if (!user || user.is_anonymous) return <Navigate to="/auth" replace />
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
    <ToastProvider>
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
    </ToastProvider>
  )
}


// Route table consumed by vite-react-ssg (see main.jsx). Public routes ('/',
// '/documents', '/documents/:documentId') are prerendered to static HTML for
// SEO; the document detail route enumerates concrete paths from the build-time
// snapshot via getStaticPaths. Auth-gated routes stay client-rendered.
export const routes = [
  {
    element: <RootLayout />,
    children: [
      { index: true, element: <LandingPage />, entry: 'src/pages/LandingPage.jsx' },
      { path: '/auth', element: <AuthPage />, entry: 'src/pages/AuthPage.jsx' },
      { path: '/chat', element: <ChatPage /> },
      { path: '/chat/:sessionId', element: <ChatPage /> },
      { path: '/documents', element: <DocumentsPage />, entry: 'src/pages/DocumentsPage.jsx' },
      {
        path: '/documents/:documentId',
        element: <DocumentDetailPage />,
        entry: 'src/pages/DocumentDetailPage.jsx',
        getStaticPaths: () => documentPaths,
      },
      { path: '/privacy', element: <PrivacyPage />, entry: 'src/pages/PrivacyPage.jsx' },
      { path: '/terms', element: <TermsPage />, entry: 'src/pages/TermsPage.jsx' },
      { path: '/account', element: <AccountRoute><AccountPage /></AccountRoute> },
      { path: '*', element: <Navigate to="/" replace /> },
    ],
  },
]
