# Tasks

All 10 milestones are done. The last column says what was actually run to check each one.

| # | Milestone | Checked by |
|---|---|---|
| 1 | Scaffold: repo, Makefile, `.env.example`, Docker Compose, CI | `make` targets run locally; Docker Compose config validates |
| 2 | Demo data: made-up platform, 20 internal docs, 2 vendor packs, 27 test cases | Used by every test and evaluation |
| 3 | Reading files and search | Backend tests; `make retrieval-test` |
| 4 | Tool server with 7 read-only tools | Backend tests, including real tool-server calls |
| 5 | Agent: 5 skills, 14-step workflow, limits, live progress | Backend tests running full analyses (payments, CRM, failures, project isolation) |
| 6 | Report and review:<br>• classifications, coverage, readiness<br>• vendor answers, re-run, what-changed view | Backend tests; browser walkthrough; demo-guide steps re-run |
| 7 | Web app: new analysis, report (5 tabs), Settings (knowledge base, evaluations, configuration); evidence and trace panels; diagrams; exports | 9 frontend tests; 3 browser tests; manual check with no console errors |
| 8 | AI mode with Ollama or Claude | **Ollama:** real runs with llama3.2<br>**Claude:** tested with a fake model only |
| 9 | Evaluations: `make eval`, reports, Settings → Evaluations tab | Rules only: 26/27 (both search modes)<br>AI mode: 7/8 |
| 10 | Docs, screenshots, secret scan | Screenshots taken from the running app; `make secret-scan` and `make lint` pass |

## Not verified

- **Claude:** calls to the real Claude API (no API key was available).
- **Docker:** building and running the Docker images (Docker wasn't running).

## Known issues

- **CRM test case:** `ana-03` fails on two judgment calls (duplicate contacts, change feed paging). The expected answers were written first and were not changed to make it pass.
- **Keyword-only search:** it misses the webhook standard for the query "webhook signatures". This is kept as an expected-failure test; hybrid search finds it.

## Notes

- **Intel Macs:** some Python packages have no ready-made builds there, so uv is set to pick versions that install on every supported platform.
- **Bugs found while testing, now fixed:**
  - `make reset-demo` deleted the wrong index file.
  - Indexing skipped documents whose vectors were missing.
  - Search said "hybrid" when it was really keyword-only.
