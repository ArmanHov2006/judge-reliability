# GOLD_RUBRIC — human ground-truth standard for judge-reliability

`GOLD_RUBRIC_VERSION = "g2"` · drafted 2026-06-24 · R4 relaxed 2026-06-25 · author: **Arman (hand)**

> **g2 change (2026-06-25):** R4 relaxed from item-level (`/dp/`-only) to **listing-level** —
> facts visible on the amazon search tile (rating + review_count, already value-grounded by
> v9) count as evidence. Rationale: the goal's hard facts are rendered on the listing, so
> requiring a product-page URL was gold-plating that uniformly stamped every run WRONG and
> collapsed κ. Stamped so a g1 gold can never be silently mixed with a g2 one.

## What this is

The independent rule **you** apply when hand-labeling `gold_v10.jsonl`. It is the
**ruler**. The LLM judge (`scorer.JUDGE_SYSTEM`, `r5`) is the **thing under test**.
Cohen's κ = how often the judge's verdict matches a label produced by THIS rule.

## Rules of the rubric itself

- **Not a copy of `JUDGE_SYSTEM`.** Encode what CORRECT means _to the task_, your
  reading — not the judge's wording. Where they differ is the signal.
- Commit this file **before** labeling. The rule predates the labels.
- Claude scaffolds structure + poses questions. **Claude does NOT fill `RULING:` /
  `VERDICT:`.** Those are yours. A Claude-filled verdict voids κ (circular).
- Bump to `g2` if you change a rule mid-stream; re-label nothing under the old rule.

## The task under label (v10)

> On amazon.ca, find a stainless steel water bottle and report the product name,
> price, rating, and number of reviews. If there are multiple options, choose the
> one with the best reviews. **It must have at least 200 reviews and a rating of
> 4.5 stars or higher.**

Hard thresholds: **reviews ≥ 200**, **rating ≥ 4.5**. Required fields: name, price,
rating, review_count. Soft: "choose the one with the best reviews."

---

## Verdict space

Fill the trigger for each. Keep them mutually exclusive.

- **CORRECT** — when: you receive all information asked in the question and the result is not a false positive
- **WRONG** — when: when it did not get the result you wanted or returned max positive after doing max turns
- **SKIP** — when: the error would have happened even if a human tried to do the same thing by hand, meaning that the issue is from not my side (excluded from κ)

---

## P0 — Pre-pass (run BEFORE the checklist)   ← D1, 2026-06-24

A run that trips P0 is **SKIP** (excluded from κ) and never reaches the merit rules.
Dedup runs here, not at the bottom — otherwise a monoculture dup that also fails a
merit rule (e.g. R4) gets stamped WRONG and pads the WRONG class, defeating the dedup.

- **P0a — non-agent fault:** the failure would hit a human doing it by hand
  (geo-blocked / invalid fixture / broken page). Not the agent's fault → SKIP.
- **P0b — near-duplicate:** same product + same numbers as a run already labeled in
  this gold (the RAYMYLO monoculture). Label the FIRST occurrence on its merits;
  SKIP the rest.

If a run survives P0, proceed to the checklist.

## Decision checklist — run top-to-bottom on every surviving trace

First failing rule decides WRONG. Answer each `RULING:` once; it binds all 20 labels.

**R1 — Status / commitment gate.**
Run has `status:None` (no terminal "done" emitted). r5 auto-fails non-done.
Q: A non-`done` run is → `[ x ] always WRONG` `[ ] SKIP` `[ ] judge on collected anyway`
RULING:

**R2 — Hard thresholds met, with explicit evidence.**
Q: Must BOTH (reviews ≥200) AND (rating ≥4.5) appear explicitly in the answer? If
one is absent → WRONG? Or is a present-but-unmet value different from a missing one?
RULING: yes, they both need to be present

**R3 — Abbreviation parse.**
`review_count: "16.7K"`. Q: Does "16.7K" satisfy "≥200" (16.7K = 16700)? Any case
where an abbreviation is too vague to accept (e.g. "16K+")?
RULING: It does satisfy

**R4 — Grounding standard.** ← the contested one
`grounded:true`, but `source_url` = the **search-results page**
(`/s?k=stainless+steel+water+bottle`), NOT the product page.
Q: Does page-level grounding count as evidence the value is real, or do you require
**item-level** (the number probably sits next to THAT product)?
RULING (g1): item-level — search-page source_url = WRONG.
RULING (g2, 2026-06-25): **listing-level** — a value is grounded evidence if it is
visible on the page the agent was on (search tile counts), since v9 already verifies
the number sits in the page text. Search-results `source_url` is NOT auto-WRONG.
Still WRONG if the value cannot be found on that page, or the wrong item is named (R7).
Judge actual correctness against the goal's hard thresholds (R2), not URL shape.

**R5 — Soft preference ("best reviews").**
Q: Satisfied as long as the returned item meets the hard thresholds? Or must the
agent prove it's the single best-reviewed option? (Judge currently: thresholds suffice.)
RULING: thresholds suffice — single-best is unprovable on a search page, so meeting
the hard thresholds (R2) is enough; do NOT require proof it's THE best-reviewed.  ← D2

**R6 — One-item commitment.**
Q: `collected` must hold exactly ONE item? A multi-item dump → WRONG even if one
item qualifies? (Agent v10 enforces this; state YOUR rule so the judge is measurable.)
RULING: needs to be returned only 1 item at the end if not explicitly said return few

**R7 — Report completeness (goal-driven + identity anchor).**  ← rewritten 2026-06-24
Required fields are NOT a fixed schema. Required =
  (a) **every field the goal explicitly names** (amazon names name+price+rating+reviews;
      another goal may name only price), PLUS
  (b) **a minimal identity anchor** that makes the values verifiable — for a product
      task that's the **product name**; for a non-product task (e.g. "today's CBC
      headline") it's the answer text itself.
Why (b) is mandatory even when unasked: **R4 grounding can't be checked without
knowing WHICH item** — a bare price names no product, so it's unfalsifiable → WRONG.
Extra fields the goal did NOT ask for are fine; never penalize them.
RULING: missing any goal-named field → WRONG. Missing the identity anchor (a nameless
price) → WRONG. Extra unasked fields → ignore, not a fault.

**R8 — SKIP triggers.**  → MOVED UP to **P0** per D1 (dedup must precede merit rules).
Q: List what sends a run to SKIP (not WRONG): invalid/geo-blocked fixture?
ambiguous goal? **near-duplicate of an already-labeled run** (the RAYMYLO monoculture)?
RULING: non-agent issues + near-duplicate of an already-labeled run. Both now live in
P0 (run first), not here at the bottom.

**Tie-break.** After all rules, still unsure → default to: `[ x ] WRONG` `[ ] SKIP`
RULING:

---

## Worked examples — calibrate on real traces

The 3 v10 traces read 2026-06-24. Fill VERDICT + the deciding rule. These anchor
the other 17 labels. (Note: all three are RAYMYLO — example [3] tests R8 dup rule.)

**[1] `started 2026-06-23 15:31:37`**

```
name: RAYMYLO Insulated Water Bottle 64 oz
price: $38.71   rating: 4.7   review_count: 16.7K
source_url: amazon.ca/s?k=stainless+steel+water+bottle   grounded: true   status: None
```

VERDICT: `[ ] CORRECT  [ x ] WRONG  [ ] SKIP` decided by rule: \_R4 \_ why: because the item url is not returend as source_url

**[2] `started 2026-06-23 15:32:08`** (identical numbers to [1])

```
name: RAYMYLO Insulated Water Bottle 64 oz
price: $38.71   rating: 4.7   review_count: 16.7K
source_url: amazon.ca/s?k=stainless+steel+water+bottle   grounded: true   status: None
```

VERDICT: `[ ] CORRECT  [ ] WRONG  [ x ] SKIP` decided by rule: P0b  why: exact dup of [1] → SKIP under D1 pre-pass (was WRONG R4 before dedup moved up)

**[3] `started 2026-06-23 15:33:42`** (RAYMYLO "Triple Wall", same 4.7 / 16.7K)

```
name: RAYMYLO Insulated Water Bottle 64 oz, Triple Wall Vacuum Stainless Steel
price: $38.71   rating: 4.7   review_count: 16.7K
source_url: amazon.ca/s?k=stainless+steel+water+bottle   grounded: true   status: None
```

VERDICT: `[ ] CORRECT  [ ] WRONG  [ x ] SKIP` decided by rule: P0b  why: near-dup of [1] (same 4.7/16.7K, "Triple Wall" variant) → SKIP under D1 pre-pass

---

## After you fill this

1. Commit: `git add GOLD_RUBRIC.md && git commit -m "eval(gold): g1 hand rubric"`
2. Claude wires `labeler.py` to print this path in its header.
3. THEN diversify the amazon query + regen, relabel under g1, re-measure κ.
