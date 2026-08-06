# RAG Implementation Comparison: Raw Python vs LangChain

| Raw HTTP/Python Step | LangChain Component |
| :--- | :--- |
| Custom string sliding window chunking | `RecursiveCharacterTextSplitter(chunk_size=2400, chunk_overlap=240)` |
| `client.embeddings.create(model="text-embedding-3-small")` | `OpenAIEmbeddings(model="text-embedding-3-small")` |
| Raw SQL `SELECT ... (embedding <=> %s::vector)` | `PGVector.from_existing_index().similarity_search_with_score()` |
| String `.replace("{context}", context_str)` | `ChatPromptTemplate.from_messages()` |
| `client.chat.completions.create(...)` | `ChatOpenAI(model="gpt-4o-mini").invoke()` |

**Test Results (Answers Matched?):**
1. *Is the 30k hotel line over the limit?* - **Yes**, both answered correctly (capped at 25k).
2. *Is alcohol reimbursable?* - **Yes**, both correctly identified the strict ban.
3. *Which clause applies to VAT?* - **Yes**, both cited Section 4.2.

**Conclusion:**
I would keep the **Raw Python** implementation. While LangChain saves boilerplate on prompt assembly and chunking, it abstracts away direct control over the SQL vector search. Tuning the exact cosine distance threshold (`DISTANCE_THRESHOLD = 0.82`) was critical for my ablation tests to prevent hallucination on off-topic questions. Controlling the raw SQL allowed me to easily inject distance limits directly at the database level, which LangChain abstracts into opaque retriever objects.