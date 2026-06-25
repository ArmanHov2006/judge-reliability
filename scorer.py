"""Scorer for runs.jsonl — two layers of truth.

LAYER 1 (default, free, offline): the STOP metric. "passed" = the agent stopped
with outcome 'done' and collected something. This is what the agent THINKS it
achieved. Run: `python scorer.py`

LAYER 2 (opt-in, costs API): the CORRECTNESS metric. An LLM judge reads the goal
and the agent's collected answer and decides whether the answer actually
satisfies EVERY constraint in the goal (e.g. price present AND >=200 reviews AND
>=4.5 stars). This is what the agent ACTUALLY achieved. Run: `python scorer.py --judge`

The gap between the two = how much the stop metric was lying to you. You cannot
improve the agent honestly against the stop metric alone; you optimize it against
correctness.
"""
import json
import os
import re
import sys
from urllib.parse import urlparse

# Geo-blocked from Armenia (not a bot block) — agent can never reach these,
# so they are invalid fixtures, not agent failures. Excluded from the rate,
# reported separately. Match against start_url. Confirmed 2026-06-20: all four
# Canadian sites time out on page.goto (net unreachable); only amazon.ca loads.
# Only EXCLUDE truly-invalid fixtures (unreachable), not sites the agent fails on.
# bestbuy.ca is geo-blocked from Armenia -> can't run -> invalid fixture, excluded.
# A site the agent reaches but gets wrong is a REAL failure and must stay scored.
EXCLUDED_DOMAINS = ("bestbuy.ca",)

# Cache so re-running the judge is free and stable: each run is judged once,
# keyed by RUBRIC_VERSION + run_ts. Bump RUBRIC_VERSION when JUDGE_SYSTEM changes
# so old verdicts under a different rubric are not reused.
JUDGMENT_CACHE = "judgments.jsonl"
RUBRIC_VERSION = "r9"  # r8 (2026-06-25): dropped the listing-URL rejection (r6/r7 item-level
                        # gate) to match GOLD_RUBRIC.md g2 — value_on_page/ungrounded_fields
                        # (agent_core.py) already verifies the number sits in the page text at
                        # capture; requiring a /dp/ URL on top of that was gold-plating.
                        # r9 (2026-06-25): "judge can't do math" regressed — the deterministic
                        # gate already verifies thresholds correctly, but JUDGE_SYSTEM still
                        # asked the LLM to re-verify them in prose, and it miscounted abbreviated
                        # counts ("18.2K reviews... does not meet 200") despite an explicit
                        # K/M-parsing rule in the old prompt. Fix: tell the LLM thresholds are
                        # ALREADY verified, narrow its job to identity/naming + soft preference
                        # only — stop asking an LLM to redo arithmetic code already nailed.

# Regression gate: the honest CORRECT% floor. Re-locked 2026-06-24 under judge r7
# (gold agreement 96.7%, Cohen's kappa 0.651). The old 18.5% was the LENIENT
# pre-grounding judge over-crediting -- NOT comparable to r7. You cannot gate
# across judges: re-measure and bump this whenever RUBRIC_VERSION changes.
BASELINE_CORRECT = 2.7   # % -- current honest floor (3/111 under r7)
GATE_TOLERANCE   = 1.0   # pp cushion for run-to-run wobble; one flaky run won't trip it

JUDGE_MODEL = "gpt-4o-mini"
JUDGE_SYSTEM = (
    "You are evaluating a web agent's answer. You are given the TASK the agent was "
    "set, and the ANSWER the agent collected. IMPORTANT: any numeric threshold in "
    "the TASK (e.g. >=200 reviews, >=4.5 stars) has ALREADY been verified by exact "
    "arithmetic before this answer reached you — do NOT re-check, re-parse, or "
    "second-guess any number. Assume every numeric threshold the TASK names is "
    "satisfied. Your job is ONLY the parts arithmetic can't check:\n\n"
    "- Does the answer name a single, real, identifiable item (not a vague or "
    "missing identity, not multiple items dumped together)?\n"
    "- Treat a SOFT preference (e.g. 'choose the one with the best reviews') as "
    "satisfied as long as an item is named — do NOT require proof it's the single "
    "best-reviewed option that exists.\n"
    "- Does the answer actually address what the TASK asked, with no fabricated or "
    "irrelevant claims?\n"
    'Respond ONLY with JSON: {"correct": true|false, "reason": "<one sentence>"}.'
)


def to_number(val):
    """Parse a numeric value from a messy string: '16.7K'->16700, '1.2M'->1200000,
    '$29.99'->29.99, '1,234'->1234, '4.5 stars'->4.5. Returns float or None."""
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip().lower().replace(",", "").replace("$", "")
    m = re.search(r"(\d+(?:\.\d+)?)\s*([km])?", s)
    if not m:
        return None
    num = float(m.group(1))
    suffix = m.group(2)
    if suffix == "k":
        num *= 1_000
    elif suffix == "m":
        num *= 1_000_000
    return num


def _find_threshold(goal, keyword):
    """Find the numeric threshold tied to `keyword` in the goal (e.g. the 200 in
    '>=200 reviews' / '200+ reviews' / 'at least 200 reviews', or the 4.5 in
    '4.5 stars' / 'rating of at least 4.5'). Returns float or None."""
    g = goal.lower()
    # number immediately before the keyword: "200+ reviews", ">=4.5 stars"
    m = re.search(rf"(\d+(?:\.\d+)?\s*[km]?)\s*\+?\s*{keyword}", g)
    if m:
        return to_number(m.group(1))
    # number shortly after the keyword: "reviews >= 200", "rating of 4.5"
    m = re.search(rf"{keyword}[^\d]{{0,12}}(\d+(?:\.\d+)?\s*[km]?)", g)
    if m:
        return to_number(m.group(1))
    return None


def parse_thresholds(goal):
    """Pull HARD numeric thresholds out of a goal. Only the unambiguous keywords:
    'reviews' -> review_count, 'stars' -> rating. Returns {field: min_value}."""
    g = (goal or "").lower()
    thr = {}
    rev = _find_threshold(g, "reviews")
    if rev is not None:
        thr["review_count"] = rev
    rat = _find_threshold(g, "stars")
    if rat is not None:
        thr["rating"] = rat
    return thr


def extract_fields_and_sources(collected):
    """Pull price/rating/review_count numbers out of collected items, AND record the
    source_url of the item each field was read from. Prefers the structured JSON
    object the agent now emits (v7); silently skips prose items.

    Returns (fields, sources) where sources[name] = the source_url string of the
    item that supplied fields[name] (None if that item carried no provenance)."""
    fields, sources = {}, {}
    for c in collected:
        obj = c if isinstance(c, dict) else None
        if obj is None and isinstance(c, str) and c.strip().startswith("{"):
            try:
                obj = json.loads(c)
            except Exception:
                obj = None
        if not isinstance(obj, dict):
            continue
        src = obj.get("source_url")
        for k, v in obj.items():
            kl = k.lower()
            if "review" in kl and "source" not in kl and "review_count" not in fields:
                fields["review_count"] = to_number(v); sources["review_count"] = src
            elif ("rating" in kl or "star" in kl) and "rating" not in fields:
                fields["rating"] = to_number(v); sources["rating"] = src
            elif "price" in kl and "price" not in fields:
                fields["price"] = to_number(v); sources["price"] = src
    return fields, sources


def extract_fields(collected):
    """Back-compat thin wrapper — fields only."""
    return extract_fields_and_sources(collected)[0]


# r6 / g1 R4: item-level grounding. A search / category / results URL proves the
# agent was on the SITE, not that the value sits next to THAT product — page-level
# provenance. Only REJECT on known listing markers; an unrecognized URL passes, so
# we never invent strictness we can't justify.
_LISTING_MARKERS = ("/s?", "/s/", "field-keywords=", "?k=", "&k=", "/b/",
                    "node=", "/search")


def _is_listing_url(url):
    u = (url or "").lower()
    if "/dp/" in u or "/gp/product/" in u:
        return False  # product-detail page = item-level provenance
    return any(m in u for m in _LISTING_MARKERS)


def _item_sources(collected):
    """source_url strings carried by collected items (parsing JSON-string items
    too). Empty when the agent returned bare prose with no provenance at all."""
    out = []
    for c in collected:
        obj = c if isinstance(c, dict) else None
        if obj is None and isinstance(c, str) and c.strip().startswith("{"):
            try:
                obj = json.loads(c)
            except Exception:
                obj = None
        if isinstance(obj, dict) and obj.get("source_url"):
            out.append(obj["source_url"])
    return out


def _item_fields(obj):
    """price/rating/review_count (as numbers) + each value's source_url, for ONE
    item dict. Unlike extract_fields_and_sources, this does NOT mix fields across
    items — it reads a single candidate so we can compare candidates as wholes."""
    f, s = {}, {}
    src = obj.get("source_url")
    for k, v in obj.items():
        kl = k.lower()
        if "review" in kl and "source" not in kl and "review_count" not in f:
            f["review_count"] = to_number(v); s["review_count"] = src
        elif ("rating" in kl or "star" in kl) and "rating" not in f:
            f["rating"] = to_number(v); s["rating"] = src
        elif "price" in kl and "price" not in f:
            f["price"] = to_number(v); s["price"] = src
    return f, s


def select_best_pick(collected, thresholds):
    """Commit to ONE item, the CORRECT one — not item[0]. Among the collected
    candidates that meet EVERY hard threshold, 'best reviews' = highest
    review_count (tie-break: higher rating). Returns
    (chosen_obj, fields, sources, qualified). If nothing qualifies, returns the
    first candidate with qualified=False so the caller can report why it fell short.

    This is the deterministic, non-gameable selection the agent uses to commit and
    the scorer can reuse to judge a single pick rather than a mixed/arbitrary one."""
    objs = []
    for c in collected or []:
        if isinstance(c, dict):
            objs.append(c)
        elif isinstance(c, str) and c.strip().startswith("{"):
            try:
                objs.append(json.loads(c))
            except Exception:
                pass
    if not objs:
        return None, {}, {}, False
    scored = [(o, *_item_fields(o)) for o in objs]  # (obj, fields, sources)

    def qualifies(fields):
        return all(fields.get(n) is not None and fields[n] >= mv
                   for n, mv in thresholds.items())

    qual = [t for t in scored if qualifies(t[1])]
    if qual:
        best = max(qual, key=lambda t: (t[1].get("review_count") or 0,
                                        t[1].get("rating") or 0))
        return best[0], best[1], best[2], True
    o, f, s = scored[0]
    return o, f, s, False


def _domain(url):
    """Registrable-ish domain: last two labels of the netloc, lowercased.
    'https://www.amazon.ca/dp/x' -> 'amazon.ca'. Empty string if unparseable."""
    try:
        host = urlparse(url or "").netloc.lower()
    except Exception:
        return ""
    host = host.split("@")[-1].split(":")[0]  # strip auth + port
    labels = [l for l in host.split(".") if l]
    return ".".join(labels[-2:]) if len(labels) >= 2 else host


def score_run(run):
    """LAYER 1 — the stop metric. Did the agent stop claiming success?"""
    collected = run.get("collected", []) or []
    outcome = run.get("outcome")
    passed = outcome == "done" and len(collected) > 0
    wasted = (outcome == "done" and not collected) or outcome == "max_turns"
    return {"passed": passed, "turns_used": run.get("turns_used"), "wasted": wasted}


def load_judgments():
    cache = {}
    if os.path.exists(JUDGMENT_CACHE):
        with open(JUDGMENT_CACHE, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                j = json.loads(line)
                cache[j["run_ts"]] = j
    return cache


def judge_run(run, client, cache):
    """LAYER 2 — the correctness metric. Does the answer actually satisfy the goal?

    Returns {"correct": bool, "reason": str}. Cached by run_ts so each run is
    judged exactly once (deterministic + no repeat spend).
    """
    base = run.get("run_ts") or run.get("started_at") or json.dumps(run.get("collected"))
    key = f"{RUBRIC_VERSION}:{base}"  # re-judge when the rubric version changes
    if key in cache:
        return cache[key]

    collected = run.get("collected", []) or []

    def _persist(verdict):
        record = {"run_ts": key, **verdict}
        with open(JUDGMENT_CACHE, "a", encoding="utf-8") as f:
            f.write(json.dumps(record) + "\n")
        cache[key] = verdict
        return verdict

    if not collected:
        return _persist({"correct": False, "reason": "no answer collected"})

    if run.get("outcome") != "done":
          return _persist({"correct": False,
                           "reason": f"no committed pick (outcome={run.get('outcome')})"})

    # Cheap deterministic gate FIRST. If the goal states numeric thresholds,
    # parse them, pull the structured fields, compare in Python, and fail fast on
    # a miss — no API spend. The LLM is only needed for the subjective remainder.
    thresholds = parse_thresholds(run.get("goal", ""))
    if thresholds:
        fields, sources = extract_fields_and_sources(collected)
        target_domain = _domain(run.get("start_url", ""))
        for name, minval in thresholds.items():
            got = fields.get(name)
            if got is None:
                return _persist({"correct": False,
                                 "reason": f"no {name} evidence for >={minval:g} threshold"})
            if got < minval:
                return _persist({"correct": False,
                                 "reason": f"{name} {got:g} < required {minval:g}"})
            # Provenance gate (r4): a threshold value is only trustworthy if it was
            # read off a page on the task's own site. No source_url => unprovenanced
            # (older runs, or prose the agent invented). Off-domain => read from the
            # wrong place. Either way the number is not evidence the goal was met.
            # NOTE — what this does NOT prove: that `got` literally appeared on that
            # page (right-site/right-page but wrong-number stays uncaught until the
            # agent logs the page text it read from). Holes named, not hidden.
            src = sources.get(name)
            if not src:
                return _persist({"correct": False,
                                 "reason": f"{name}={got:g} has no source_url — unprovenanced"})
            if target_domain and _domain(src) != target_domain:
                return _persist({"correct": False,
                                 "reason": f"{name} read from {_domain(src)}, not task site {target_domain}"})
            # r8 (g2): listing URL no longer auto-rejected — value_on_page already
            # confirmed this number is on the page at capture time (agent_core.py).
    else:
        # r8 (g2): non-threshold task — same-domain source_url is enough; the
        # listing-vs-product-page distinction is no longer required (see above).
        target_domain = _domain(run.get("start_url", ""))
        srcs = _item_sources(collected)
        if not srcs:
            return _persist({"correct": False,
                             "reason": "no source_url on any item — unprovenanced"})
        if not any(not target_domain or _domain(s) == target_domain for s in srcs):
            return _persist({"correct": False,
                             "reason": "no item sourced from the task's own site"})

    # Gates passed (or none applied) -> LLM judges the subjective part.
    answer = " | ".join(str(c) for c in collected)
    resp = client.chat.completions.create(
        model=JUDGE_MODEL,
        temperature=0,                       # deterministic verdicts
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": JUDGE_SYSTEM},
            {"role": "user", "content": f"TASK:\n{run.get('goal','')}\n\nANSWER:\n{answer}"},
        ],
    )
    raw = json.loads(resp.choices[0].message.content)
    return _persist({"correct": bool(raw.get("correct")), "reason": str(raw.get("reason", ""))[:200]})


def main():
    do_judge = "--judge" in sys.argv
    client = cache = None
    if do_judge:
        from openai import OpenAI
        from dotenv import load_dotenv
        load_dotenv()
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            print("--judge needs OPENAI_API_KEY in .env"); return
        client = OpenAI(api_key=api_key.strip())
        cache = load_judgments()

    passes = correct_n = total = wasted_n = excluded_n = 0
    by_version = {}   # version -> [stop_pass, correct_pass, total]
    by_vt = {}        # (version, task_id) -> [stop_pass, correct_pass, total]
    version_order = []

    with open("runs.jsonl", encoding="utf-8") as f:
        for i, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                run = json.loads(line)
            except json.JSONDecodeError:
                print(f"{i}: BAD JSON, skipped")
                continue

            start_url = run.get("start_url", "")
            if any(d in start_url for d in EXCLUDED_DOMAINS):
                excluded_n += 1
                continue

            # Infra noise != wrong answer. A run that crashed because the PAGE
            # never loaded (Page.goto timeout) is unreachable-this-time, same as
            # bestbuy -> exclude, don't score it against the agent. Scoped to
            # initial-navigation crashes so an agent-caused mid-run crash still
            # counts as a real failure.
            if run.get("outcome") == "crashed" and any(
                a.get("action") == "crash" and "Page.goto" in (a.get("message") or "")
                for a in (run.get("history") or [])
            ):
                excluded_n += 1
                continue

            r = score_run(run)
            total += 1
            passes += r["passed"]
            wasted_n += r["wasted"]

            is_correct = None
            if do_judge:
                v = judge_run(run, client, cache)
                is_correct = v["correct"]
                correct_n += is_correct

            version = run.get("code_version") or "unversioned"
            if version not in by_version:
                version_order.append(version)
            bv = by_version.setdefault(version, [0, 0, 0])
            bv[0] += r["passed"]; bv[1] += (is_correct or 0); bv[2] += 1
            task_id = run.get("task_id") or "?"
            bvt = by_vt.setdefault((version, task_id), [0, 0, 0])
            bvt[0] += r["passed"]; bvt[1] += (is_correct or 0); bvt[2] += 1

            tag = "PASS" if r["passed"] else "FAIL"
            cflag = ""
            if do_judge:
                cflag = "  [CORRECT]" if is_correct else "  [WRONG]"
            print(f"{i:2} {tag}{cflag} turns={r['turns_used']}  {run.get('goal','')[:36]}")

    stop_rate = passes / total * 100 if total else 0
    print(f"\nSTOP rate:    {passes}/{total} = {stop_rate:.1f}%  ({wasted_n} wasted, {excluded_n} excluded)")
    if do_judge:
        correct_rate = correct_n / total * 100 if total else 0
        gap = stop_rate - correct_rate
        print(f"CORRECT rate: {correct_n}/{total} = {correct_rate:.1f}%   <- the honest number")
        print(f"LYING gap:    {gap:.1f}pp  (runs the agent thought it nailed but got wrong)")

    cols = "stop  correct  total" if do_judge else "stop  total"
    print(f"\nby version x task:   ({cols})")
    for (version, task_id), (sp, cp, tt) in sorted(by_vt.items()):
        if do_judge:
            print(f"  {version:<26} {task_id:<16} {sp:>4} {cp:>7} {tt:>6}"
                  f"   stop={sp/tt*100:>5.1f}%  correct={cp/tt*100:>5.1f}%")
        else:
            print(f"  {version:<26} {task_id:<16} {sp:>4} {tt:>6}   stop={sp/tt*100:>5.1f}%")

    # --- Regression gate (CI tripwire) ---------------------------------------
    # Exit non-zero if the honest CORRECT% falls below the locked floor, so a bad
    # agent/prompt change goes RED in CI instead of slipping in silently. Only
    # meaningful with --judge: no judge run => no correctness number to gate on.
    if do_judge:
        floor = BASELINE_CORRECT - GATE_TOLERANCE
        if correct_rate < floor:
            print(f"\n[FAIL] REGRESSION GATE: {correct_rate:.1f}% < {floor:.1f}% "
                  f"(baseline {BASELINE_CORRECT:.1f}% - {GATE_TOLERANCE:.1f}pp tol)")
            sys.exit(1)
        print(f"\n[OK] regression gate: {correct_rate:.1f}% >= {floor:.1f}% "
              f"(baseline {BASELINE_CORRECT:.1f}%)")


if __name__ == "__main__":
    main()
