# judge-reliability

This repository holds a Playwright web agent, an LLM judge for its answers, and the files used to compare the judge with saved labels. It has the saved label sets, the labelling script, the scorer, the rubric, and the cached judge verdicts. Older versions where agreement was low are kept too.

The judge checks any review-count and rating limits in the goal, and the source site, in Python before it asks the LLM. `score_gold.py` then compares the judge's verdicts with the saved labels (raw agreement and Cohen's kappa).

---

## The numbers

| Label set | Rows | Labels | Judge rubric | Agreement | Cohen's kappa | Notes |
|---|---|---|---|---|---|---|
| `gold_g1_clean.jsonl` | 30 | 29 wrong / 1 correct | r7 | 29 of 30 | 0.651 | The r7 rule was tuned on this set (commit `f4cdf3d`). With only 1 "correct" label, a judge that always said "wrong" would also agree on 29 of 30. |
| `gold_v9.jsonl` | 16 | 15 correct / 1 wrong | r7 | 3 of 16 | 0.019 | Not a separate test set: 9 of these 16 runs are also in `gold_g1_clean.jsonl`, and 8 of those 9 have the opposite label there. |
| `gold_v11_diverse.jsonl` | 25 | 25 correct / 0 wrong | r9 | 18 of 25 | 0.000 | Only one label class. See finding 1. |

`gold_g1.jsonl` has 35 rows: the same 30, plus 5 earlier labels that the message of commit `1e169da` calls "pre-g1". It has 33 wrong and 2 correct labels. Under r7 it scores 33 of 35, kappa 0.47.

The data under these numbers:

- `runs.jsonl`: 175 saved agent runs on four sites. 133 are on amazon.ca, 14 on sportchek.ca, 14 on canadiantire.ca and 14 on cbc.ca. 24 of the 175 failed to load the first page (8 Canadian Tire, 8 CBC, 7 SportChek, 1 Amazon). `scorer.py` leaves those 24 out of its scores.
- `judgments.jsonl`: 499 cached judge verdicts. 472 are keyed by rubric version (r3 to r9) and run. 27 older ones are keyed by run only. Many runs are judged more than once, under different rubric versions.

---

## Finding 1: kappa says nothing when the labels have only one class

`gold_v11_diverse.jsonl` holds 25 saved labels. All 25 are "correct".

When every label is "correct", the expected agreement `p_e` equals the observed agreement `p_o`, so

```
kappa = (p_o - p_e) / (1 - p_e) = 0
```

whenever the judge says "wrong" at least once. If the judge said "correct" every time, `p_e` would be 1 and kappa would be undefined (`score_gold.py` prints "undefined (one class only)" in that case). Either way, the number does not tell you how good the judge is.

Lesson: before reporting kappa, check how the labels are split. A label set with one class cannot give a meaningful kappa.

## Finding 2: the labels and the judge both changed between sets

`gold_v9.jsonl` was committed on 2026-06-23. Version g1 of `GOLD_RUBRIC.md` was committed on 2026-06-24, after it. Most v9 answers cite a search page: 14 of the 16 give an amazon.ca search URL (`/s?k=` or `/s/ref`) as their source. 15 of the 16 are labelled correct. The later g1 rule rejected search pages as a source.

The judge changed too. Rubrics r6 and r7 added a rule in `scorer.py` that rejects listing and search pages as sources, and r7 was tuned on `gold_g1_clean.jsonl`.

Under r7, all 13 disagreements on `gold_v9.jsonl` go the same way: the judge said "wrong" and the label said "correct". None go the other way.

Lesson: a label set is only valid for the rubric version it was labelled under. If the rubric changes, relabel, or say clearly that the score compares across versions.

## Finding 3: one repeated query makes a set look bigger than it is

15 of the 16 v9 runs used the same Amazon query (a stainless steel water bottle). The other one is a CBC headline task. 11 of the 16 gave the same single answer: the RAYMYLO Insulated Water Bottle 64 oz at $38.71, rated 4.7 with 16.7K reviews. One more lists that bottle second, and another names a different RAYMYLO listing with the same rating and review count. So the 16 rows carry much less information than 16 different tasks would.

Later batches (`run_diverse.py` and `run_diverse2.py`) list 12 different Amazon products. `gold_v11_diverse.jsonl` covers 9 of them. No product is the first answer in more than 4 of its 25 rows, but the new set had only "correct" labels (finding 1), so kappa still could not be measured.

## Finding 4: how to get "wrong" labels

`HANDOFF.md` records a decision to add more varied queries rather than pick queries likely to fail. Picking queries to force a label split would bias the label set.

---

## Two judge changes from scoring against the labels

Commit `746020e` (rubric r7 to r9) records two changes:

- **Out-of-date URL rule.** Rubric r8 removed the listing-URL rejection from `judge_run` in `scorer.py`, to match `GOLD_RUBRIC.md` g2. The same rule is still in `rejudge_once` in `score_gold.py`, which the `--flip` mode uses.
- **Limits checked twice.** Under r8, the LLM rejected an answer with "18.2K reviews" as not meeting "at least 200 reviews" (see the r8 entries in `judgments.jsonl`). Python had already checked that limit. Rubric r9 changed `JUDGE_SYSTEM` to tell the LLM that numeric limits are already verified. The LLM still receives the full answer, including the review count and rating. The problem did not go away: under r9, 4 of the 7 rejections on `gold_v11_diverse.jsonl` still object to review counts written like "130.1K". The two 18.2K runs were still rejected, for a different reason.

Raw agreement on `gold_v11_diverse.jsonl` was 0 of 25 under r7, 15 of 25 under r8 and 18 of 25 under r9. Kappa was 0.000 each time. The r8 and r9 changes were made against these same 25 labels, so the 72% is not a test on new data. It does show that raw agreement and kappa can move separately.

---

## What is in here

| File | What it is |
|---|---|
| `agent_core.py` | The agent: a Playwright browser loop driven by an OpenAI model (`gpt-4o-mini`). Each run is appended to `runs.jsonl` |
| `api.py` | FastAPI app with `POST /run {goal, start_url}` that calls the agent |
| `run1_bestbuy.py`, `run2_sportchek.py`, `run3_canadiantire.py`, `run4_cbcnews.py`, `run5_amazon.py`, `run_diverse.py`, `run_diverse2.py` | Run scripts, one per site or batch. No saved run uses BestBuy (`scorer.py` excludes it as geo-blocked) |
| `regen_v9.py` | Re-runs the four reachable tasks with the current agent code. It was written to make the v9 runs |
| `scorer.py` | Scores `runs.jsonl`. With `--judge` it runs the judge and exits with an error if the judge's "correct" rate drops below 1.7% |
| `score_gold.py` | Compares the judge with a label set: raw agreement, Cohen's kappa, over- and under-credit. `--flip` re-judges runs to look for verdicts that change |
| `labeler.py` | Command-line tool for saving labels |
| `GOLD_RUBRIC.md` | The labelling rubric, versioned (g1, g2) |
| `gold.jsonl`, `gold_g1.jsonl`, `gold_g1_clean.jsonl`, `gold_v9.jsonl`, `gold_v10.jsonl`, `gold_v11_diverse.jsonl` | Saved label sets, one file per version |
| `judgments.jsonl` | 499 cached verdicts. 472 are keyed by rubric version and run, 27 older ones by run only |
| `runs.jsonl` | 175 saved agent runs on four sites |
| `BASELINE.md` | Notes on earlier baseline measurements |
| `HANDOFF.md` | Working notes with the reasoning behind each decision |
| `clothing_agent.py`, `diagnostic.py` | Older scripts that use the Anthropic API |

## Running it

There is no `requirements.txt`. Run everything from the repo root, because the file paths are relative.

Scoring only needs two packages:

```bash
pip install openai python-dotenv
```

`score_gold.py` exits unless `OPENAI_API_KEY` is set (in the environment or a `.env` file), even when every verdict it needs is already cached. Then:

```bash
python score_gold.py --gold gold_v11_diverse.jsonl
```

The cache holds r9 verdicts for all 25 rows of this set, so this run makes no API calls. From the cache, the result should be 18 of 25 agreeing (72.0%), kappa 0.000, 0 over-credit and 7 under-credit.

The 0.651 and 0.019 rows in the table are r7 results. The current code uses r9, and the cache has no r9 verdicts for `gold_g1_clean.jsonl` or `gold_v9.jsonl`. Running the command on those files would make new paid API calls and would not reproduce the table.

To run the agent itself you also need `playwright`, `fastapi` and `uvicorn`, plus `playwright install chromium`. Then `python run5_amazon.py` runs one Amazon task, or `uvicorn api:app` serves the API (the docstring in `api.py` says not to use `--reload` on Windows). The agent also needs `OPENAI_API_KEY`, and it opens a visible Chromium window.

The verdict cache matters for stable numbers. The judge (`gpt-4o-mini`, `temperature=0`) is not deterministic across re-judges. `BASELINE.md` records one re-judge that flipped a verdict and moved the correct rate by 1.3 points (9 to 10 of 75). A cache wipe re-runs the LLM part of every verdict. The Python checks give the same result each time. If you change the rubric, expect the verdicts to move.

## Limits

- Not a general eval framework. It is one setup, for one agent, on one family of tasks.
- Small. The label sets have 16 to 35 rows each, so every number above is given with its count.
- Not finished. `HANDOFF.md` plans a third varied batch (`run_diverse3.py`) to get a label set with both classes, so kappa can be measured. That script is not in the repo.
