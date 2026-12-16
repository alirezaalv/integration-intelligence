# Search

The agent searches the internal docs (`knowledge_base/`) and the current project's uploaded files.

## Indexing

`make ingest` reads every document in `knowledge_base/`:

1. Reads the header: id, title, category, status, version, and which document replaces it.
2. Splits the document into passages by heading, keeping line numbers.
3. Adds each passage to two indexes:
   - a **keyword index** (SQLite FTS5);
   - a **meaning index** (Chroma vectors from Ollama's `nomic-embed-text`).

Unchanged documents are skipped, unless their vectors are missing. `make reindex` rebuilds everything.

Uploaded files are indexed the same way, but only their own project can see them. They are removed from the index when deleted.

Never indexed:
- **Demo vendor answers** (`vendor-clarifications.md`): they only enter through the review flow.
- **Evaluation answers** (`evaluations/expected_results/`).

## Searching

```mermaid
flowchart LR
  Q[query] --> K[keyword search]
  Q --> V[meaning search]
  K --> F[combine the two rankings]
  V --> F
  F --> D[push outdated docs down]
  D --> R[results]
  F --> S["outdated docs that matched<br/>(returned separately)"]
```

- **Hybrid search** runs both searches and merges the two rankings (reciprocal-rank fusion).
- **Outdated documents** are ranked lower, not hidden. If one would have made the top results, it is returned separately as `superseded_matches`. That is how the demo spots the conflict between the deprecated `KB-ARCH-900` and the newer `KB-ADR-007`.
- **Honest labels:** every result says which mode actually ran. If Ollama isn't running, or no vectors matched, the result says `lexical` and gives the reason. The Knowledge base and Configuration tabs (under Settings) show this too.

## Quality

`make retrieval-test` measures 10 labelled queries in each available mode. Results are in [evaluations.md](evaluations.md): all 10 find a relevant document in the top 5, in both modes.

**Known weakness** (kept as an expected-failure test in `backend/tests/test_retrieval.py`):
- **Query:** "webhook signatures".
- **Keyword-only search:** ranks the monitoring guide above the webhook standard, which falls outside the top 5.
- **Hybrid search:** ranks the webhook standard third.

The document set is small and made up, so these numbers say little about larger collections.
