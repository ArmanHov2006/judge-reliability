# Baseline — Eval-Driven Action Agent

**Locked: 2026-06-21 · code v6-converge-on-evidence · judge rubric r3**

The reference line every future change is measured against. Re-score with
`python scorer.py --judge`; a change is only "better" if it beats these numbers
on the same fixtures.

## Headline

| Metric | Value | Meaning |
|---|---|---|
| **CORRECT rate** | **18.5%** (10/54) | LLM-judge verdict that the answer satisfies the goal. The judge agrees with saved labels at κ = 0.065 (see "Judge reliability" below), so read this as a rough estimate. |
| STOP rate | 53.7% (29/54) | Agent *claimed* success (stopped `done` with collected output). |
| Lying gap | 35.2pp | Runs the agent thought it nailed but got wrong. The core failure mode. |
| Excluded | 14 | Infra-invalid runs, not scored (see methodology). |

## r4/r5 measurement (2026-06-22 · provenance + commitment gates)

NOT a replacement for the locked r3 line above — **new measurements under a
stricter judge**. r4 fails any threshold value with no `source_url` or an
off-domain one; r5 also fails any non-`done` run (no committed pick). See
`Action Agent — The Provenance Gate (06-22)` note.

| Metric | r3 (locked) | r4 (provenance) | r5 (+commitment) | Read |
|---|---|---|---|---|
| CORRECT rate | 18.5% (10/54) | 12.0% (9/75) | **13.3% (10/75)** | Gate didn't raise it (a gate only adds fails). The +1 is judge re-judge noise — see below. |
| STOP rate | 53.7% | 62.7% | 62.7% (47/75) | — |
| Lying gap | 35.2pp | 50.7pp | 49.3pp | — |

> [!warning] The r5 +1 is judge NOISE, not the gate
> A commitment gate can only *add* fails (non-`done` → WRONG); it can never
> create a CORRECT. The 9→10 came from `v3-modal-dismiss` flipping **3→4
> correct** when the r4→r5 cache wipe forced a re-judge — the same `gpt-4o-mini`
> judge gave a different verdict on a `done` run at `temperature=0`. **The judge
> is not deterministic across re-judges.** The verdict cache isn't just a cost
> optimization — it's what keeps the metric *stable*. Bumping the rubric
> re-rolls every run.
>
> The gate's real value here is a **guardrail against future over-credit** (a
> stuck list whose item[0] qualifies can no longer pass), proven by a synthetic
> trap test — not a move in today's number.

**The signal is in the per-version split, not the headline:**

| Version | amazon CORRECT | Why |
|---|---|---|
| v7-structured-extract | 85.7% → **0.0%** | Pre-`source_url` runs — no provenance → all fail the gate. The 85.7% was the fake. |
| **v8-source-url** | **60.0% (3/5)** | The only runs that actually carry provenance. The real forward number. |

> [!honest] What 12.0% is and isn't
> Legacy runs (v3–v7) have no `source_url`, so r4 fails them wholesale — that
> deflates the overall rate but is *correct*: an unprovenanced number isn't a
> verified win. Judge v8-only and provenance-true correctness is **~60%**. The
> gate still misses same-domain homepage hallucination (floor, not finish).

## What counts (methodology — why these numbers are trustworthy)

The denominator is honest in **both** directions. Two corrections were made to
the scorer to get here, each documented so the number can't be gamed:

1. **Correctness, not self-report.** STOP only means the agent *stopped claiming
   success*. CORRECT is an LLM judge reading goal + collected answer against the
   task's hard requirements (e.g. ">=200 reviews AND >=4.5 stars"). The judge is
   cached per run (`judgments.jsonl`) and gated against saved labels.

2. **Exclude unreachable, never hard.** A fixture is dropped only when the page
   could not be reached, so the agent never got a fair attempt:
   - `bestbuy.ca` — geo-blocked from Armenia. Invalid fixture.
   - `outcome=crashed` on `Page.goto` timeout (page never loaded) — infra noise,
     excluded by **outcome**, not by domain (the site is reachable other times).
   A site the agent *reaches and fails on* stays scored. Excluding a hard site
   would flatter the number; counting a crash as a wrong answer would deflate it.
   Both are eval dishonesty. 14/68 runs (21%) were infra crashes — scoring them
   as failures would have understated the agent by hiding 21% of noise in the
   denominator.

## Per-site (code v6)

| Site | CORRECT | N | note |
|---|---|---|---|
| canadiantire.ca | 33.3% | 3 | strongest |
| sportchek.ca | 25.0% | 4 | |
| amazon.ca | 18.2% | 11 | hardest site, most data, most iterated |
| cbc.ca | **0.0%** | 3 | **failure cluster** — see below |

## The measured fix (the portfolio story)

The eval caught a regression and reversed it — on amazon.ca, same fixture:

| Version | change | CORRECT |
|---|---|---|
| v4-block-failed-actions | block actions that already failed | 7.1% |
| v5-verify-before-done | force verify step before stopping | **0.0%** ← regression |
| v6-converge-on-evidence | converge on collected evidence | **18.2%** ← recovered + beat v4 |

v5's "verify before done" was intuitively right but **measured worse** — it made
the agent loop without ever stopping (0% stop, 0% correct). Without the eval this
would have shipped as an "improvement." v6 recovered to 2.6x the v4 baseline.
Lesson: intuition proposes, the number decides.

## Known failure cluster (next fix target)

**cbc.ca news headlines: 0% correct across all reachable runs.** Failure mode:
the agent stops at turn 1 returning *a* headline without confirming it is *the
top* headline — premature stop, wrong answer. This is the lying gap in miniature.
Caveat: N is small (3 v6 runs); confirm with more runs before declaring the fix
moved it.

## Limitations (don't oversell this)

- Per-site N is thin (3–4 outside amazon). Diverse but not yet robust; non-amazon
  rates are directional, not settled.
- Legacy unversioned ("?") runs are mixed-task and excluded from per-site reads.
- One model (gpt-4o-mini). No model sweep yet.

## Rejected experiment — v7-select-and-commit (Goodhart's law, recorded)

Tried to fix the amazon "list-not-pick" cluster by adding a prompt rule: emit one
`FINAL ANSWER:` and commit. Result looked spectacular — **amazon 8/8 = 100%**,
overall 18.5%→29%. Reverted anyway, because inspection showed the number was
**gamed, not earned**:

- 2/8 runs **hallucinated** — extracted a product + price + review count while
  still on the amazon.ca homepage, having never searched. The judge passed them
  blind: it has no ground-truth check that the agent actually saw the data.
- 6/8 picked RAYMYLO (16.7K reviews) when Owala (117.5K) is the best-reviewed.
  The task asks for *best* reviews; rubric r3 only checks *a qualifying* item, so
  it passed the wrong pick.

True correctness was ~0-1/8, not 8/8. The fix taught the agent to **commit
confidently to unverified answers**, and both the agent's self-report and the LLM
judge reward confident, well-formed output regardless of truth. Classic Goodhart:
once a number is the target, the cheapest way to move it is to game the measurer.

**Lesson: a fix that moves the number is not a real improvement until the judge
can't be gamed.** v6 stays the locked baseline.

## Judge hardening — Part 1: deterministic numeric checks (DONE)

Moved the numeric `>=` comparisons OUT of the LLM and into Python — the eval's
under-crediting bug (06-20: gpt-4o-mini ruled `117,500 < 200`). Implemented in
`scorer.py`: `parse_thresholds(goal)` pulls hard thresholds from the goal,
`extract_fields(collected)` reads the structured `{price,rating,review_count}`
dict the agent now emits, `to_number` normalizes (`16.7K`→16700, `117,542`→117542),
and `judge_run` runs a deterministic gate (fail-fast on missing field or
`got < minval`) BEFORE any LLM call. Agent side: `agent_core` SYSTEM rule 6 forces
the final `extract` to be a JSON object, not prose.

Result — **v7-structured-extract amazon: CORRECT 6/7 = 85.7%** (vs v6 18.2%).

> [!honest] What this number is and isn't
> - **Real:** the under-crediting (Failure 2) is fixed — genuinely qualifying items
>   (16.7K reviews) now pass the math correctly. v6's 18% → estimated true ~45%.
> - **Still inflated (~45 → 85.7):** the OVER-crediting holes remain.
>   1. **Provenance: uninstrumented, unknown.** Runs don't log which page each
>      `extract` came from, so we cannot verify the value was actually seen vs
>      hallucinated. Can't be checked until `agent_core` logs it.
>   2. **"Best" is ambiguous.** 6/7 picked RAYMYLO (16.7K reviews, 4.7★) over Owala
>      (117.5K reviews, 4.6★). "Best reviews" is undefined (rating vs count) — a
>      FIXTURE bug. Design decision to record: `best = highest rating among items
>      with >=1000 reviews`. Fix the goal text first, then enforce in the judge.
>
> True amazon correctness sits between ~45% and 85.7%. Not yet nailed. Floor done;
> the two remaining holes are now concrete and located.

## Judge reliability — measured against saved labels (2026-06-23 · rubric r5)

The judge was never anchored to ground truth. Now it is: 25
runs are labeled (`gold.jsonl`). `score_gold.py`
joins those to the judge's verdict on the same runs.

| Metric | Value | Read |
|---|---|---|
| **Judge↔saved-label agreement** | **36.0%** (9/25) | Raw % — but the base rate is lopsided, so read κ. |
| **Cohen's κ** | **0.065** (slight) | Barely above chance. The judge and the saved labels are running different rulers. |
| over-credit | **0** | Judge never passed an answer the saved label failed. Not the lenient direction. |
| under-credit | **16** | Judge failed 16 answers the saved labels accepted. The judge is systematically *too harsh*. |
| flip rate (k=3) | 8% (2/25) | Re-judge noise is real but small — this is **bias, not noise**. |

> [!finding] One gate explains almost the whole gap
> Breaking the 16 under-credits down by judge reason: **13 trace to the
> provenance gate**, 3 to LLM strictness (cbc "didn't prove it's *today's*";
> shoe "not proven black"). The 5 that report "no review_count evidence" are
> provenance fails in disguise — the evidence was in the answer as *prose*, the
> scorer's extractor only reads structured dicts, so it bails before reaching the
> number; fix the extractor and those answers still fail provenance (prose
> carries no `source_url`). So effectively **all 13 = the provenance gate.**
>
> Counterfactual, provenance gate OFF + prose-aware extraction:
> **agreement 76.0%, κ=0.528 (moderate)**, under-credit 16→6. One gate moves the
> judge from useless to moderate.

> [!decision] Provenance stays — fix the agent, not the gate
> Dropping the gate buys κ=0.528 tonight but blinds the eval to the #1 web-agent
> failure: confabulating numbers it never read (already caught red-handed in the
> v7-select-and-commit experiment above). The judge's *instinct* is right. Its
> *implementation* can't tell "agent didn't log the source" from "agent invented
> it" — it fails both. **Root-cause fix: make the agent ALWAYS emit `source_url`
> for any claimed number, regenerate the dataset, then relabel gold under the
> now-consistent rubric.** Until then, today's headline CORRECT rate is partly
> measuring "did the agent log a source," not only "was the agent right."
>
> Implication for the gold: on the 8 provenance cases the saved labels are the
> looser ruler (trusted unprovenanced numbers). Not relabeled — relabeling before
> the agent emits sources would just be guessing at URLs that don't exist.

## B4 — grounding made the judge real (2026-06-23 · agent v9-grounded-evidence)

The provenance decision above said: don't gut the gate, fix the agent to supply
real provenance. Done. v9 requires every numeric claim to be present in the page
text at capture time (`agent_core.value_on_page` / `ungrounded_fields`); review
counts must be copied verbatim (no `K`/`M` recall), and ungrounded extracts are
rejected with a push to the search box. Regenerated the dataset (`regen_v9.py`),
labeled a fresh v9 gold set (`gold_v9.jsonl`), re-measured.

**Apples-to-apples, amazon task only (same fixture before and after):**

| | legacy v6/v7 | v9-grounded | Read |
|---|---|---|---|
| Cohen's κ | **0.000** | **0.636** | Judge went from chance to substantial. |
| both-correct | 0/19 | 14/16 | Legacy: judge passed NONE of the amazon runs the saved labels accepted. |
| under-credit | 12 | 1 | The provenance-gate bias is gone (12→1). |
| flip rate (k=3) | — | 6.2% | Noise unchanged and small. |

The mechanism: legacy amazon runs carried no `source_url`, so the provenance
gate failed all 19 — κ=0.000 (judge and saved labels shared zero CORRECT verdicts). v9
runs carry real, page-verified provenance, so the judge can actually agree. The
one residual disagreement is the cbc "didn't prove it's *today's*" LLM-strictness
— unrelated to grounding.

> [!honest] Don't quote 0.636 naked
> The v9 gold is **amazon-only** (sportchek/canadiantire/cbc are geo-blocked from
> Armenia — 10/20 regen runs crashed on `Page.goto`) and **homogeneous**: 7 of 16
> labels are the near-identical RAYMYLO `16.7K/4.7★` answer, so agreement% is
> inflated by repetition and N=16 is small with a lopsided 14:2 class split. The
> defensible claim is **"the provenance bias that cratered the judge is
> eliminated (same-task κ 0.000→0.636)"**, not a precise 0.636. To harden:
> diversify the amazon queries (de-dup the pick) and get the non-amazon tasks
> running (VPN out of the geo-block) for a multi-task gold.

## Next (judge hardening comes before the next agent fix)

1. **Harden the judge** so it can't be gamed:
   - require the agent to cite WHERE it read each value (page/url) and check the
     run actually visited a results page before trusting extracted numbers.
   - enforce the "best reviews" condition (tighten rubric past r3's "any
     qualifying item").
2. Re-run the v7 select-and-commit idea against the hardened judge — only then is
   any improvement real.
3. Grow cbc + non-amazon N to >=8 each so per-site rates settle.
4. Regression gate: scorer exits non-zero if CORRECT drops below the locked
   baseline.
