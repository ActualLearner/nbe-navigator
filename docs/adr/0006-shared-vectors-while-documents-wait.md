# ADR 0006: Several passages share one vector while documents wait

Status: accepted (2026-12-22).

## Context

Gemini's free tier embeds 1,000 texts a day, whatever their length up to 2,048 tokens.
We use 800 and send passages of 1,000 characters. On 2026-12-22 the 439 documents
waiting for vectors held 19,244 passages: 24 days, with no Ministry of Revenue
document searchable, so chat could not answer any tax question.

Two things were measured on the 48 questions of the retrieval evaluation set, against
a copy of the 20,812 production passages, reading 10 passages per question.

Passages with less than a fifth of their characters in English words are Amharic, text
in fonts from before Unicode, or bare figures. Without them search finds the same
answers, and 5,009 of the 19,244 waiting passages need no vector.

One vector for four neighbouring passages, simulated as the mean of theirs, costs
little when search returns every passage that ties for the last place:

| Documents embedded this way | Passages found |
|---|---|
| None | 42 of 48 |
| The ones that hold the answers | 41 |
| All | 40 |

With five to a vector it found 5 fewer than with four.

Keyword search over the waiting passages was the alternative that needs no vectors. It
put the answer in the first 10 passages for 8 of 18 questions about them.

## Decision

- Leave passages with almost no English out of the index.
- While the waiting documents exceed a day's budget, embed four neighbouring passages
  as one text and store its vector with each of them. Search returns all passages that
  tie for the last place.
- When no document waits, embed those documents again passage by passage.
- Store a document's new passages before deleting its old ones, so it stays searchable.

## Consequences

- The backlog needs 3,723 vectors: 5 days instead of 24, laws first.
- 28 of the 439 waiting documents have no English passage and leave the queue. The
  library still lists them.
- Answers from a document with shared vectors are slightly worse until it is redone.
  A document over 800 passages would keep them for good. None is that long today.
- A real vector of a longer text is not the mean of its parts. Check the numbers with
  `manage.py run_retrieval_eval`.
