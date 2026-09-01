# judge-reliability

**My LLM judge scored κ = 0.651. On held-out data it scored κ = 0.019. The problem turned out to be my ruler, not my judge.**

This repository is the harness I built to check whether an LLM-as-judge could be trusted to score my own agent — and the record of what happened when I checked properly. It contains the gold sets, the labelling tooling, the scorer, the rubric, and the judgment logs, including the versions where the numbers were bad.

The interesting content here is not the judge. It is the four ways the *measurement* was broken while the numbers looked fine.

---

## The numbers

| Gold set | n | Labels | Cohen's κ | What it measures |
|---|---|---|---|---|
| `gold_g1.jsonl` | 35 (30 after dedup) | mixed | **0.651** | Tuned-on. The judge had been iterated against this set. |
| `gold_v9.jsonl` | 16 | 15 correct / 1 wrong | **0.019** | **Held-out. Effectively chance.** |
| `gold_v11_diverse.jsonl` | 25 | 25 correct / 0 wrong | **0.000** | Degenerate — see finding 1. |

Underlying the above: **175 logged agent runs** (`runs.jsonl`) and **499 judgments** (`judgments.jsonl`) across five live e-commerce and news sites (BestBuy, SportChek, Canadian Tire, CBC, Amazon), 32 commits.

The agent being judged has a separately measured honest task-correctness of **13–15 %**, against a **53.7 % rate at which it claimed success** — a 35-to-49 percentage-point gap between what it thought it had done and what it had actually done (`BASELINE.md`). That gap is the reason a trustworthy judge mattered enough to build this.

---

## Finding 1 — κ is degenerate when the gold set has no negative variance

`gold_v11_diverse.jsonl` holds 25 hand-labelled items. **All 25 are labelled correct.** Zero are wrong.

With `P(human = WRONG) = 0`, the expected-agreement term `p_e` collapses to equal the observed agreement `p_o`, so

```
κ = (p_o − p_e) / (1 − p_e) = 0
```

identically — **no matter how good the judge is.** A perfect judge and a coin-flip judge both score κ = 0 on that set.

This is not a labelling mistake. The queries were commodity products (skillet, kettle, lamp) with one obvious winner, and the agent genuinely found it every time it reached `done`. **The wall was the gold set's lack of negative variance, not the judge's skill.**

The practical consequence, and the thing worth stealing from this repo: **before reporting κ, check the marginal distribution of your gold labels.** A single-class gold set cannot produce a meaningful agreement statistic, and reporting κ = 0 from one reads as "the judge is worthless" when the correct reading is "this measurement is undefined".

## Finding 2 — label drift across rubric versions destroyed the held-out score

`gold_v9` was labelled on 2026-06-23. `GOLD_RUBRIC.md` version g1 was written on 2026-06-24 — *after*. The v9 labels therefore encode the older standard, under which a search-results URL counted as an acceptable answer; the g1 rubric forbids it.

So the held-out κ of 0.019 was not measuring an overfitted judge. It was measuring **a judge scored against labels written under a different definition of correct.** All 13 disagreements pointed the same direction (judge says WRONG, human says CORRECT), which is the signature of a systematic definitional gap rather than noise.

**Rule that came out of it: a gold set is only valid for the rubric version it was labelled under.** Change the rubric, re-label — or state loudly that the score is cross-version and therefore not comparable.

## Finding 3 — a monoculture in the eval set makes n a lie

The first held-out set was built from a single query, which returned the same product (RAYMYLO) again and again. After deduplication, the effective n dropped to about 4. The set *looked* like sixteen independent items and behaved like four.

**Diversifying the queries — not hand-picking harder ones — was the fix.** Which leads to:

## Finding 4 — I refused to make the number better the easy way

The obvious way to get a measurable κ was to hand-pick queries likely to make the agent fail, forcing WRONG labels into the gold set.

I did not do that, and the reason is written into the repo's own handoff notes: **selecting eval items to force a particular label distribution is p-hacking the gold set — the exact failure this harness exists to catch in the judge.** Importing it into the ruler would have made every number downstream meaningless.

The honest alternative was to scale n with *more diverse* queries and accept that "zero WRONG after 30 items" is itself a finding: on commodity threshold tasks, the agent is genuinely reliable when it reaches `done`.

---

## Two real judge bugs the scoring found

Scoring the judge against the gold set was not a formality. It surfaced two live defects:

- **Stale gate code.** `scorer.py` still enforced the old g1 `/dp/` URL gate after the rubric had moved on. The judgment was current; the code was not. Deleted.
- **Threshold re-verification.** The judge was re-asking the LLM to verify numeric thresholds that a deterministic gate had already checked correctly — and the LLM miscounted **"18.2K reviews" as failing a ">= 200" threshold.** The fix was not a better prompt: it was to **narrow the judge's job to identity and naming, and tell it the thresholds are pre-verified.**

That second one generalises into the rule I use now: **withholding beats instructing.** Do not tell a language model not to do arithmetic. Withhold the numbers and let the deterministic code do the comparison.

Raw agreement moved 0 % → 60 % → 72 % across these fixes while **κ stayed at 0.000 the whole time** — a clean demonstration that raw agreement and chance-corrected agreement can move independently, and that quoting the first without the second is how eval results get oversold.

---

## What is in here

| File | What it is |
|---|---|
| `GOLD_RUBRIC.md` | The rubric, versioned. The definition of "correct" that every label depends on |
| `gold_g1.jsonl`, `gold_v9.jsonl`, `gold_v10.jsonl`, `gold_v11_diverse.jsonl` | Hand-labelled gold sets, kept at every version rather than overwritten |
| `labeler.py` | The hand-labelling tool |
| `score_gold.py` | Scores the judge against a gold set — the κ computation |
| `scorer.py` | The regression gate: exits non-zero below the honest CORRECT floor |
| `judgments.jsonl` | 499 judge verdicts, with the cache that keeps the metric stable across re-runs |
| `runs.jsonl` | 175 agent runs across five sites |
| `run*_*.py` | The run scripts, one per site and batch |
| `BASELINE.md` | The locked baseline every change is measured against |
| `HANDOFF.md` | The working record, including the reasoning behind each decision above |

## Reproducing

```bash
python score_gold.py --gold gold_v11_diverse.jsonl
```

The verdict cache in `judgments.jsonl` is load-bearing, not a cost optimisation: the judge (`gpt-4o-mini`, `temperature=0`) is **not deterministic across re-judges**, and a cache wipe re-rolls every verdict. One observed re-judge flipped a run's verdict and moved the headline rate by a full point. If you bump the rubric, expect the whole set to move and say so.

## What this is not

- Not a general-purpose eval framework. It is one harness, built for one agent, on one task family.
- Not a large study. The gold sets are tens of items, not thousands, and every number above carries its n for that reason.
- Not finished. The next step recorded in `HANDOFF.md` is a third diverse batch to get a gold set with real negative variance, at which point κ becomes measurable rather than degenerate.

The point of publishing it is not that the numbers are good. It is that they are **honest, versioned, and reproducible — including the versions where they were bad.**
