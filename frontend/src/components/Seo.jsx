import { Head } from 'vite-react-ssg'
import { canonicalUrl } from '@/lib/seo'

/**
 * Per-route document head for SEO. Rendered into the prerendered HTML at build
 * time (via vite-react-ssg / react-helmet-async) and updated on the client.
 */
export default function Seo({ title, description, path, type = 'website', jsonLd = null }) {
  const url = canonicalUrl(path)
  return (
    <Head>
      <title>{title}</title>
      {description && <meta name="description" content={description} />}
      <meta property="og:title" content={title} />
      {description && <meta property="og:description" content={description} />}
      <meta property="og:type" content={type} />
      <meta property="og:site_name" content="Birr AI" />
      {url && <meta property="og:url" content={url} />}
      {url && <link rel="canonical" href={url} />}
      <meta name="twitter:card" content="summary_large_image" />
      {jsonLd && (
        <script type="application/ld+json">{JSON.stringify(jsonLd).replace(/</g, '\\u003c')}</script>
      )}
    </Head>
  )
}
