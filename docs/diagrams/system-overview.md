# System Overview — C4 Context Diagram

Shows how NBE Navigator sits between its users and the external services it depends on.

```mermaid
C4Context
    title NBE Navigator — System Context

    Person(founder, "FinTech Founder", "Queries regulations to ensure compliance")
    Person(officer, "Compliance Officer", "Validates regulatory interpretations")
    Person(engineer, "Software Engineer", "Queries API programmatically")

    System(nbe_navigator, "NBE Navigator", "RAG chatbot API that answers questions about National Bank of Ethiopia directives")

    System_Ext(groq, "Groq API", "Hosts Llama 3.3 70B — generates answers")
    System_Ext(gemini, "Google Gemini API", "Generates vector embeddings (gemini-embedding-001)")
    System_Ext(nbe_site, "NBE Website", "Source of official directives (PDFs)")

    Rel(founder, nbe_navigator, "POST /api/chat/", "JSON/HTTPS")
    Rel(officer, nbe_navigator, "POST /api/chat/", "JSON/HTTPS")
    Rel(engineer, nbe_navigator, "POST /api/chat/", "JSON/HTTPS")

    Rel(nbe_navigator, groq, "Sends prompt + context", "HTTPS")
    Rel(nbe_navigator, gemini, "Sends text chunks for embedding", "HTTPS")
    Rel(nbe_navigator, nbe_site, "Scrapes directives (Phase 2)", "HTTPS")
```
