import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ArrowRight, ArrowUpRight } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'

const SUGGESTIONS = ['What does this document require?', 'Who does this apply to?']

/** Opens the chat with a question that is answered from this document alone. */
export default function AskAboutDocument({ id, title }) {
  const navigate = useNavigate()
  const [question, setQuestion] = useState('')
  const ask = text => navigate(`/chat?${new URLSearchParams({ doc: id, docTitle: title, q: text.trim() })}`)

  return (
    <section className="publication-ask" aria-labelledby="publication-ask-title">
      <h2 id="publication-ask-title">Ask about this document</h2>
      <form onSubmit={event => { event.preventDefault(); ask(question) }}>
        <Input
          value={question}
          onChange={event => setQuestion(event.target.value)}
          placeholder="What would you like to know?"
          aria-label="Ask about this document"
        />
        <Button type="submit" disabled={!question.trim()}>Ask<ArrowRight aria-hidden="true" /></Button>
      </form>
      <div className="publication-question-suggestions">
        {SUGGESTIONS.map(text => (
          <button key={text} type="button" onClick={() => ask(text)}>
            {text}<ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        ))}
      </div>
    </section>
  )
}
