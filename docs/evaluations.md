# Evaluations

`make eval` runs 27 test cases through the real system and compares each result with an answer written by hand beforehand.

| Path | Contents |
|---|---|
| `evaluations/datasets/cases.json` | The cases. Extra test files are in `datasets/fixtures/`. |
| `evaluations/expected_results/labels.json` | The answers. The agent's tools can't read them, and each one is read only after its case has run. |
| `evaluations/reports/` | One report per run. Also shown in the app under **Settings → Evaluations**. |

## The cases

| Group | Count | What is tested |
|---|---|---|
| Request type | 6 | Recognising replacements, migrations, comparisons, troubleshooting, vague requests, and a new integration in unusual wording |
| Search | 10 | Finding the right internal document in the top 5. The current decision record must rank above the outdated one. |
| Full analysis | 11 | See the list below. |

The 11 full analyses:
- **Demos:** the payments and CRM demos, before and after approved vendor answers
- **Payments variants:** a contract that adds cancellation; a contract with an idempotency key; a vendor statement that transfers can't be cancelled
- **CRM variant:** no webhooks
- **Edge cases:** a requirement with no vendor docs; a document with hidden instructions (prompt injection); a vendor the rules were never tuned on (messaging)

## What is measured

| Measure | Meaning |
|---|---|
| Request type accuracy | Requests recognised correctly |
| Tool precision / recall | Of the tools called, how many were expected / of the expected tools, how many were called |
| Search Recall@5 / MRR | A relevant document in the top 5 / how high the first relevant one ranks (1.0 = first) |
| Classification accuracy | Requirements given the expected classification |
| Critical gap recall | Expected critical gaps that the report lists |
| Evidence validity | Cited sources that really exist |
| Unsupported claim rate | Claims whose sources share few words with them |
| Time, tool calls, AI tokens | Per analysis |

## Results (15 Dec 2026, laptop, local Ollama)

| Measure | Rules only, hybrid search | Rules only, keyword search | AI mode (llama3.2), 8 cases |
|---|---|---|---|
| Cases passed | 26 / 27 | 26 / 27 | 7 / 8 |
| Request type accuracy | 100% | 100% | 100% |
| Tool precision / recall | 85.5% / 100% | 85.5% / 100% | 85.2% / 100% |
| Search Recall@5 / MRR | 1.0 / 1.0 | 1.0 / 1.0 | not run |
| Classification accuracy | 93.8% | 93.8% | 88.2% |
| Critical gap recall | 100% | 100% | 100% |
| Evidence validity | 100% | 100% | 100% |
| Unsupported claim rate | 6.6% | 6.6% | 0% |
| Time per analysis (median / slowest 5%) | 2.4 s / 2.5 s | 1.7 s / 1.9 s | 80 s / 95 s |
| Tool calls / AI tokens per analysis | 12.4 / 0 | 12.4 / 0 | 13.6 / 9,899 |

How to read this:
- **Hybrid is slower** than keyword search because it asks Ollama for embeddings. Times vary with the machine and whether Ollama is already warm.
- **AI mode is slow** because the model runs on the laptop.
- **Tool precision is below 100%** because the agent makes some extra calls the answers don't require (for example looking up similar past integrations).
- **The unsupported claim rate** comes from a word-overlap check. A flagged claim isn't necessarily wrong.
- **Claude was not evaluated**, because no API key was available.

## The failing case

`ana-03` (CRM demo) fails in every mode, on two requirements:

| Requirement | Expected answer | System's answer | Why the system says so |
|---|---|---|---|
| Prevent duplicate contacts | Partially supported | Supported | The vendor rejects a duplicate email with `409`. |
| Retrieve customer changes made in Orbit | Supported | Partially supported | The vendor doesn't document how paging works for changes. |

Both are judgment calls. The expected answers were written before the first run and were not changed to make the case pass.

Two other expected answers were fixed after the first run, because they were plainly wrong when checked against the input files:
- the CRM vendor's answers never mention rate limits;
- one answer used the wrong name for a classification.

## Limits

- **Small, made-up dataset:** the rules were built alongside these cases.
- **Unfamiliar vendors:** the messaging vendor (`ana-11`) and the shipping vendor in the browser test are a first check that the rules generalise, not proof that they do.
- **What the numbers mean:** use them to catch regressions, not as benchmarks.
