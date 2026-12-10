# HANDOFF — judge-reliability rung

---

## ▶ NEXT SESSION — 2026-06-26 · batch 3, chase real variance (decided, not re-litigated)

> **Where 06-25 PM landed:** diversified (12 runs, monoculture broken), relabeled 25 under
> rubric **g2** (`GOLD_RUBRIC.md` — R4 relaxed, listing-page facts now count). Scoring found
> **two real judge bugs**, both fixed: **r8** = `scorer.py` still hard-coded the OLD g1 `/dp/`
> gate after the rubric moved (stale code, not stale judgment) → deleted it. **r9** = judge
> still asked the LLM to re-verify thresholds the deterministic gate already passed correctly,
> and it miscounted "18.2K reviews" as failing ">=200" — 06-20's bug, regressed → narrowed
> `JUDGE_SYSTEM` to identity/naming + soft-preference only, told it thresholds are pre-verified.
> Raw agreement: 0%→60%→**72%**. **κ stayed 0.000 the entire time anyway** — checked the gold
> file directly: **25/25 saved labels are CORRECT, zero WRONG.** Not a labeling error — these
> are commodity queries (skillet/kettle/lamp) with one obvious winner, and the v9/v10 agent
> reliably finds it when it reaches `done`. By the κ formula, `P(label=WRONG)=0` forces
> `p_e = p_o` identically, so κ=0 no matter how good the judge is. **This wall is the gold's
> negative-variance, not the judge.** Full chain in vault:
> [[Action Agent — Stale Gate & the Returning Math Bug (06-25)]].

**Decision (made 06-25, do not re-litigate):** scale n with a 3rd diverse batch, NOT hand-picked
harder queries. Picking queries to force WRONG labels = p-hacking the gold, the exact failure
this rung exists to catch in the judge — don't import it into the ruler.

**0 · Reuse the venv:**
```powershell
$PY = "..\playwright-anthropic-app\venv\Scripts\python.exe"
```

**1 · Batch 3 — write `run_diverse3.py` (same shape as `run_diverse.py`/`run_diverse2.py`,
`TASK_VERSION = "amazon-v3-diverse"`), 6 more distinct products, no failure-engineering:**
e.g. `bluetooth speaker, office chair, phone case, garden hose, air fryer, winter gloves`.

**2 · Run + relabel the FULL pool (batches 1+2+3) in one pass, under g2:**
```powershell
& $PY run_diverse3.py
& $PY labeler.py --gold gold_v12_diverse.jsonl --task amazon-v3-diverse -n 30
```

**3 · Score — THE honest number:**
```powershell
& $PY score_gold.py --gold gold_v12_diverse.jsonl
```
- If still 0 WRONG after ~30: that's itself a finding (the agent is genuinely reliable on
  commodity-threshold amazon tasks) — write it up as the rung's honest conclusion, don't force it.
- Any WRONG appears → κ becomes measurable for real. ≥0.60 clears the rung → deploy unparked.

**4 · End-of-session gate:** answer both 06-25 Learning notes' recall drills COLD before
opening new work — [[Action Agent — Cohen's κ & the Chance-Agreement Floor (06-25)]] and
[[Action Agent — Stale Gate & the Returning Math Bug (06-25)]].

---

## ▶ SUPERSEDED — 2026-06-25 14:00 · first κ on gold_v9 (the AM plan, executed PM)

> **Status update (06-25):** r7 scored **κ=0.019 on `gold_v9`** (not a separate test set: 9 of its 16 runs are also in gold_g1_clean; vs 0.651 tuned-on `gold_g1`). 13/13 disagreements one-directional (judge WRONG, saved label CORRECT). Root cause was NOT an overfit judge — it was the **ruler**: `gold_v9` was labeled 06-23, *before* `GOLD_RUBRIC g1` (06-24), so it used the old "search-URL = fine" standard R4 forbids (**label drift**); and it's a **RAYMYLO monoculture** → after P0b dedup n≈4 → κ meaningless. **A clean κ on a separate test set is blocked on eval diversity.** Lessons → Field Manual §10.

**The wall:** one query → one product (RAYMYLO) → monoculture. **Break it = vary the query.**

**0 · Reuse the parent venv (no rebuild):**
```powershell
cd "C:\Users\Arman\projects\playwright-judge-reliability"
$PY = "..\playwright-anthropic-app\venv\Scripts\python.exe"
& $PY -c "import openai, playwright; print('venv ok')"
```

**1 · Diversify — write `run_diverse.py` (conceptual core; fixed list §9 + diverse §10.4):**
```python
import asyncio
from agent_core import run_agent

PRODUCTS = [                      # 6 varied → no single top-result repeats
    "stainless steel water bottle", "wireless mechanical keyboard",
    "cast iron skillet", "noise cancelling over-ear headphones",
    "yoga mat", "electric kettle",
]
GOAL = ("On amazon.ca, find a {p} and report the product name, price, rating, and "
        "number of reviews. Choose the one with the best reviews. It must have at "
        "least 200 reviews and a rating of 4.5 stars or higher.")
TASK_VERSION = "amazon-v3-diverse"

async def main():
    for p in PRODUCTS:
        for _ in range(2):                       # ~12 runs, real right/wrong mix
            await run_agent(GOAL.format(p=p), "https://www.amazon.ca",
                            task_version=TASK_VERSION)

asyncio.run(main())
```

**2 · Regen** (~10–15 min, pennies; amazon.ca works from Armenia, bestbuy doesn't):
```powershell
& $PY run_diverse.py
```

**3 · Relabel under g1 — 🔒 HARD GATE (~15 min):**
```powershell
& $PY labeler.py --gold gold_v11_diverse.jsonl --task amazon-v3-diverse -n 20
```
- Gotcha: labeler filters by `--version` (code_version); all these are code `v10`, so add a `--task` (task_version) filter first — ~2-line edit in `labeler.py:in_pool`:
  `if want_task and r.get("task_version") != want_task: return False` (+ parse `--task`). Isolates only the new diverse runs.
- Apply g1 strictly: **R4 item-level** — search-results URL = WRONG; only a product page (`/dp/`, `/gp/…ASIN`) lets you verify thresholds. Verdicts yours only.

**4 · Measure — THE honest number:**
```powershell
& $PY score_gold.py --gold gold_v11_diverse.jsonl
& $PY score_gold.py --gold gold_v11_diverse.jsonl --flip 3
```
- **κ ≥ 0.60** → judge generalizes, **rung clears** → move to deploy.
- **κ < 0.60** → honest gap; read disagreements (§8 discipline), fix spec or judge, never the gold.

**5 · Capture:** append the κ to `_Project.md` Log; flip the gold box `[~]→[x]` if it clears.

---

**Worktree:** `C:/Users/Arman/projects/playwright-judge-reliability`
**Branch:** `eval/judge-reliability` (forked off `e772eea`, r5 commit)
**Parent repo:** `C:/Users/Arman/projects/playwright-anthropic-app` (branch `feat/api-endpoint-and-4o-mini-swap`)

## The one job
Make the LLM judge **trustworthy**. It is currently non-deterministic — `gpt-4o-mini`
flips verdicts on the same `done` run at `temperature=0` (documented in `BASELINE.md`).
The agent's headline "~60% CORRECT (v8-source-url)" rests on a ruler that wobbles, and
the judge has **zero ground-truth labels** anchoring it. Fix that.

## Produce two numbers
1. **Judge ↔ saved-label agreement %** on a saved gold set.
2. **Judge self-consistency** — flip rate over k=3 re-judges of the same runs.
Report **Cohen's κ** next to raw agreement (base rate ~18% CORRECT → raw % over-counts;
κ corrects for chance).

## HARD GATE — do not violate
Gold labels come only from `labeler.py`. Claude must NOT label the gold set.
Judge-graded-by-judge is circular and voids the whole measurement. The saved labels
are the only ground truth in the system.

## Tiered targets
- 🟥 FLOOR: `gold.jsonl` with ≥15 labels + judge-vs-gold agreement %.
- 🟧 TARGET: ≥20 labels, agreement % + over-credit/under-credit split, flip rate (k=3).
- 🟨 STRETCH: fix worst disagreement class (tighten `JUDGE_SYSTEM` or swap judge model),
  re-measure, show agreement moved before→after.

## Runbook (B1 done, B2/B3 built — waiting on labels)
```
python labeler.py             # B1  label 20 runs -> gold.jsonl
python score_gold.py          # B2  judge vs saved labels: agreement %, kappa, over/under split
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
were fed `q` (0 rows written). Gold labels come only from `labeler.py`.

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

## Proof block — FILLED 2026-06-23 (rubric r5, 25 saved labels)
```
[x] gold labels:               25   (TARGET 20 cleared)
[x] judge↔saved-label agreement %:   36.0% (9/25)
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
v9 gold (`gold_v9.jsonl`, 16 labels), re-measured.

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

## B4.5 — DONE: commit to one best pick (agent v10-commit-best-pick)
Fixed the item[0] selection. run [15] showed the agent dumping [Bambaw 4.2★,
RAYMYLO 4.7★]; scorer read item[0]=Bambaw → WRONG (saved label agreed: no commitment).
Fixing the SCORER to cherry-pick the good item would reward shotgunning and drop
κ. Right fix at the source: `scorer.select_best_pick` chooses the best-reviewed
candidate meeting all thresholds; `agent_core.commit_best_pick` collapses
collected to that ONE item at both done points. Deterministic, no LLM call, not
gameable (v9 grounding guarantees candidates are real). No-op for threshold-free
goals / when nothing qualifies.

VERIFIED structurally (12-run v10 regen): collected size distribution {1: 7} —
every done run holds exactly one item, 0 multi, all picks qualifying + grounded.
The item[0] failure class is gone by construction. κ re-measure deferred to B5
(a homogeneous amazon re-label would just reconfirm ~0.636; worth doing only on a
diversified gold).

## Next rung (B5 candidates)
1. Diversify the gold: vary the amazon query (de-dup the RAYMYLO monoculture) +
   VPN out of the geo-block for sportchek/canadiantire/cbc → multi-task gold.
   THEN relabel under v10 and re-measure κ (this is where the number gets real).
2. Residual disagreement class: cbc "today's headline" LLM-strictness (the only
   v9 under-credit). Tighten VERIFY/JUDGE recency handling or accept it.
3. Provenance is still page-level, not item-level: source_url = the page the
   agent was on, grounding checks the value is somewhere in page text — it does
   NOT prove the number sits next to THAT product. Tighten if it bites.
