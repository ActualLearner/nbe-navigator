# Likely User Questions

This catalogue defines 50 likely questions users will ask Birr AI. The
questions are grouped by the retrieval capability needed to answer them. Each
category includes a representative acceptance case used by the regression
suite.

## 1. Collection Totals

Representative: **How many documents total has NBE released?**

1. How many documents total has NBE released?
2. How many documents are currently in the NBE Navigator collection?
3. What is the total number of NBE files you have indexed?
4. How large is the document collection?
5. How many official NBE documents can I browse here?

Expected behavior: use an exact database count, not an estimate from retrieved
text.

## 2. Category Counts

Representative: **How many of them are quarterly reports?**

1. How many of them are quarterly reports?
2. How many directives are in the collection?
3. What is the number of public notices available?
4. How many annual reports has NBE published?
5. How many financial stability reports do you have?

Expected behavior: map common user wording to the canonical harvested category
and return an exact filtered count.

## 3. Latest And Earliest Documents

Representative: **What's the most recently released document?**

1. What's the most recently released document?
2. Show me the latest public notice.
3. What is the newest directive in the collection?
4. Which annual report was released most recently?
5. What is the earliest proclamation you have?

Expected behavior: sort by publication year and month, return the requested end
of the collection, and surface the matching document.

## 4. Time-Bounded Releases

Representative: **How many documents did NBE release last quarter?**

1. How many documents did NBE release last quarter?
2. Which directives were published last month?
3. Show me NBE documents released this year.
4. How many public notices came out in 2024?
5. What reports were released this quarter?

Expected behavior: resolve relative dates against the current date and filter
using publication metadata rather than discovery timestamps.

## 5. Availability And Exact Lookup

Representative: **Do you have any public notices from 2024?**

1. Do you have any public notices from 2024?
2. Is the 2023 annual report available?
3. Can I find the latest foreign exchange directive here?
4. Do you have a financial stability report from 2022?
5. Is there a proclamation about banking business in the collection?

Expected behavior: answer yes or no from document metadata and show matching
documents when they exist.

## 6. Topic-Based Document Discovery

Representative: **Which documents mention mobile money?**

1. Which documents mention mobile money?
2. Find documents related to foreign exchange.
3. Show me files about payment instrument issuers.
4. Which NBE documents discuss bank capital requirements?
5. Find documents concerning digital lending.

Expected behavior: use semantic retrieval, resolve the retrieved chunks back to
document records, and return document cards with official source links.

## 7. Document Summaries

Representative: **Summarize the latest directive about foreign exchange.**

1. Summarize the latest directive about foreign exchange.
2. Give me a short summary of the 2023 annual report.
3. What are the main points in the latest financial stability report?
4. Explain this public notice in plain language.
5. Summarize the key changes in this regulation.

Expected behavior: retrieve document text, ground the summary in that text, and
cite the document used.

## 8. Targeted Facts And Obligations

Representative: **What are the minimum capital requirements for payment instrument issuers?**

1. What are the minimum capital requirements for payment instrument issuers?
2. What reporting deadlines does this directive impose?
3. Who is eligible to apply for this license?
4. What documents must an applicant submit?
5. What penalties does the regulation describe?

Expected behavior: answer only from retrieved NBE text and say when the
collection does not contain enough evidence.

## 9. Comparisons Across Documents

Representative: **Compare the latest two directives about foreign exchange.**

1. Compare the latest two directives about foreign exchange.
2. What changed between the 2022 and 2023 annual reports?
3. How do the mobile money and payment issuer directives differ?
4. Compare the capital requirements in these two regulations.
5. Did the latest public notice change an earlier requirement?

Expected behavior: retrieve evidence from multiple relevant documents, keep
claims attributable to their sources, and return all documents used.

## 10. Scoped And Follow-Up Questions

Representative: **Summarize this document.**

1. Summarize this document.
2. Answer using only this directive.
3. Does this document mention reporting obligations?
4. What does it say about minimum capital?
5. Can you explain section 4 in simpler terms?

Expected behavior: preserve the selected document or conversation referent,
restrict retrieval to that scope, and do not silently answer from unrelated
documents.

