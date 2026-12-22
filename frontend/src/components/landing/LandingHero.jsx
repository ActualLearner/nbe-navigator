import { Link } from 'react-router-dom'
import { ArrowUpRight, BookOpen } from 'lucide-react'
import Guilloche from '../brand/Guilloche'
import LibraryFreshness from '../documents/LibraryFreshness'
import DocumentAtlas from './DocumentAtlas'
import './landing-hero.css'

export default function LandingHero() {
  return (
    <section className="landing-hero" aria-labelledby="research-heading">
      <div className="hero-glow" aria-hidden="true" />
      <div className="bg-dots" aria-hidden="true" />
      <Guilloche
        className="-top-40 -right-44 h-[680px] w-[680px] opacity-[0.08] dark:opacity-[0.11]"
        style={{
          maskImage: 'linear-gradient(to bottom, #000 55%, transparent)',
          WebkitMaskImage: 'linear-gradient(to bottom, #000 55%, transparent)',
        }}
      />
      <div className="research-layout">
        <div className="research-intro research-enter">
          <p className="research-kicker">
            <span className="research-kicker-icon"><BookOpen size={16} aria-hidden="true" /></span>
            A clearer view of Ethiopian finance
          </p>
          <h1 id="research-heading">Find the rule.<br /><span>Follow the source.</span></h1>
          <p className="research-description">
            Make sense of Ethiopia’s financial documents. Ask a question,
            explore a directive, and go straight to the official publication.
          </p>

          <nav className="research-actions" aria-label="Start exploring">
            <Link to="/chat">Ask Birr AI <ArrowUpRight size={16} aria-hidden="true" /></Link>
            <Link to="/documents">Browse documents <ArrowUpRight size={16} aria-hidden="true" /></Link>
          </nav>
          <LibraryFreshness className="mt-6" />
        </div>

        <DocumentAtlas />
      </div>
    </section>
  )
}
