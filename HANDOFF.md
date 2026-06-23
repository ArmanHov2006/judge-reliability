# HANDOFF — judge-reliability rung

**Worktree:** `C:/Users/Arman/projects/playwright-judge-reliability`
**Branch:** `eval/judge-reliability` (forked off `e772eea`, r5 commit)
**Parent repo:** `C:/Users/Arman/projects/playwright-anthropic-app` (branch `feat/api-endpoint-and-4o-mini-swap`)

## The one job
Make the LLM judge **trustworthy**. It is currently non-deterministic — `gpt-4o-mini`
flips verdicts on the same `done` run at `temperature=0` (documented in `BASELINE.md`).
The agent's headline "~60% CORRECT (v8-source-url)" rests on a ruler that wobbles, and
the judge has **zero human ground truth** anchoring it. Fix that.

## Produce two numbers
1. **Judge ↔ human agreement %** on a gold set Arman hand-labeled.
2. **Judge self-consistency** — flip rate over k=3 re-judges of the same runs.
Report **Cohen's κ** next to raw agreement (base rate ~18% CORRECT → raw % over-counts;
κ corrects for chance).

## HARD GATE — do not violate
Gold labels are **hand-written by Arman**. Claude must NOT label the gold set.
Judge-graded-by-judge is circular and voids the whole measurement. The hand-labels
are the only ground truth in the system.

## Tiered targets
- 🟥 FLOOR: `gold.jsonl` with ≥15 human labels + judge-vs-gold agreement %.
- 🟧 TARGET: ≥20 labels, agreement % + over-credit/under-credit split, flip rate (k=3).
- 🟨 STRETCH: fix worst disagreement class (tighten `JUDGE_SYSTEM` or swap judge model),
  re-measure, show agreement moved before→after.

## Runbook (B1 done, B2/B3 built — waiting on human labels)
```
python labeler.py             # B1  hand-label 20 runs -> gold.jsonl  (ARMAN ONLY)
python score_gold.py          # B2  judge vs human: agreement %, kappa, over/under split
python score_gold.py --flip 3 # B3  judge vs itself: flip rate (the temp=0 noise)
```
- `labeler.py` samples the 47 done+collected runs (contested stratum — non-done
  runs the judge auto-fails, labeling them pads agreement % and lies to kappa).
  Hides the judge verdict (no anchoring). Resumable, keyed by `started_at`.
  Keys: c/w/s(skip)/u(undo)/q(save+quit). FLOOR 15, TARGET 20.
- `score_gold.py` IMPORTS the real judge from `scorer.py` (not a copy). B2 reuses
  the verdict cache (free, deterministic). `--flip` bypasses cache via
  `rejudge_once` to catch non-determinism; threshold-gated runs stay stable so
  any flip isolates to the LLM layer. kappa returns "undefined" if one class
  fully dominant. Proven: an all-WRONG judge = 80% raw agreement but kappa=0.0.

HARD GATE still binds: Claude must NOT run `labeler.py` to fill gold. Smoke-tests
were fed `q` (0 rows written). Gold is hand-only.

## State
- `runs.jsonl` = 89 lines, `judgments.jsonl` = 263 cached verdicts.
- `scorer.py` — Layer 1 STOP metric (free) + Layer 2 `--judge` CORRECTNESS (LLM judge).
  `RUBRIC_VERSION = "r5"`, `JUDGE_MODEL = "gpt-4o-mini"`. Verdict cache keyed by rubric+run_ts.
- `BASELINE.md` — locked r3 line: 18.5% CORRECT, 35.2pp lying gap. r4/r5 provenance+commitment
  gates documented, incl. the judge-noise warning.
- `EXCLUDED_DOMAINS = ("bestbuy.ca",)` — geo-blocked from Armenia, invalid fixtures.
- venv not copied into worktree — point at existing or rebuild.

## Off-board (do not touch)
`sentinel`, `sentinel-operator`, `architecture-landing`.

## Proof block — FILLED 2026-06-23 (rubric r5, 25 human labels)
```
[x] human gold labels (hand):  25   (TARGET 20 cleared)
[x] judge↔human agreement %:   36.0% (9/25)
[x] Cohen's κ:                 0.065 (slight — ~chance; judge is NOT trustworthy)
[x] over-credit / under-credit:0 / 16   (judge systematically TOO HARSH)
[x] flip rate (k=3):           8.0% (2/25)   — bias, not noise
[x] STRETCH disagreement class: provenance gate = 13/16 under-credits.
    Counterfactual (gate OFF + prose-aware): 36.0%→76.0%, κ 0.065→0.528 (moderate).
```

## Verdict
Judge is NOT reliable as-is (κ=0.065). It is harsh, not noisy (flip 8%). One
cause — the provenance gate — drives it. DECISION (recorded in BASELINE.md):
provenance stays (it catches the core hallucination risk); fix the AGENT to emit
source_url, not the gate. Today's CORRECT rate partly measures "did the agent log
a source," not only correctness.

## B4 — DONE 2026-06-23 (agent v9-grounded-evidence)
Made provenance real instead of gutting the gate. v9 verifies every numeric claim
is on the page at capture (`value_on_page`/`ungrounded_fields`), rejects ungrounded
extracts, pushes the agent to search. Regenerated (`regen_v9.py`), relabeled fresh
v9 gold (`gold_v9.jsonl`, 16 human labels), re-measured.

RESULT (amazon task, same fixture before/after):
```
              legacy v6/v7   v9-grounded
Cohen's κ:    0.000          0.636 (substantial)
both-correct: 0/19           14/16
under-credit: 12             1
```
Provenance bias eliminated (12→1 under-credit). Discovery: v8's source_url was
auto-stamped = current_url (theater — proved "was on a page", not "read it
there"); v9 grounds the VALUE against page text, so a recalled "117.7K" is
rejected while a read "16,743" passes.

CAVEAT (in BASELINE.md): v9 gold is amazon-only (geo killed the rest) and
homogeneous (7/16 near-dup RAYMYLO). Defensible claim = "provenance bias gone,
κ 0.000→0.636", NOT a precise 0.636.

## Next rung (B5 candidates)
1. Diversify amazon gold (de-dup the RAYMYLO pick — vary the query) + VPN out of
   the geo-block to get sportchek/canadiantire/cbc runs → multi-task gold, harden κ.
2. Fix selection: agent returns multiple items, scorer reads item[0]; a
   non-qualifying item[0] fails an otherwise-correct run (run [15] this round).
   Make the agent commit to ONE qualifying pick (beware the v7 Goodhart trap).
3. Residual disagreement class: cbc "today's headline" LLM-strictness (the only
   v9 under-credit). Tighten VERIFY/JUDGE recency handling or accept it.
