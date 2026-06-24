"""Score the judge against human gold labels — the measurement that decides
whether the judge is trustworthy.

Two questions, two modes:

  python score_gold.py            # B2: judge vs human
     Joins gold.jsonl (human truth) to the judge's verdict on the same runs.
     Reports raw agreement %, Cohen's kappa, and the over-credit / under-credit
     split. Kappa matters because the base rate is lopsided (~18% correct): a
     judge that blindly says WRONG already agrees with the human ~80% of the
     time, so raw % flatters it. Kappa subtracts that chance agreement.

  python score_gold.py --flip 3   # B3: judge vs itself
     Re-judges each gold run k times at temperature=0 and counts how often the
     verdict is NOT unanimous. A deterministic judge flips 0%. The documented
     bug is that gpt-4o-mini flips at temp=0 — this measures it. Threshold-gated
     verdicts are pure Python (always stable); flips can only come from the LLM
     layer, which is exactly the noise we are hunting.

The judge logic is the SAME logic scorer.py ships (imported, not reimplemented),
so this measures the real ruler, not a copy of it.
"""
import json
import os
import sys

import scorer  # reuse the exact judge the agent is graded by


def gold_path():
    """--gold FILE selects which gold set to score (default gold.jsonl). Lets us
    score the legacy 'before' set and the v9 'after' set separately."""
    if "--gold" in sys.argv:
        try:
            return sys.argv[sys.argv.index("--gold") + 1]
        except IndexError:
            pass
    return "gold.jsonl"


def load_gold():
    path = gold_path()
    if not os.path.exists(path):
        return []
    gold = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                gold.append(json.loads(line))
    return gold


def load_runs_by_key():
    by_key = {}
    with open("runs.jsonl", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                r = json.loads(line)
                if r.get("started_at"):
                    by_key[r["started_at"]] = r
    return by_key


def cohens_kappa(tp, tn, fp, fn):
    """Binary Cohen's kappa from a confusion matrix.
    Rows = human (correct/wrong), cols = judge (correct/wrong).
      tp = both correct, tn = both wrong,
      fp = judge correct + human wrong (OVER-credit),
      fn = judge wrong   + human correct (UNDER-credit)."""
    n = tp + tn + fp + fn
    if n == 0:
        return None
    po = (tp + tn) / n
    # marginals
    judge_correct = (tp + fp) / n
    judge_wrong = (tn + fn) / n
    human_correct = (tp + fn) / n
    human_wrong = (tn + fp) / n
    pe = judge_correct * human_correct + judge_wrong * human_wrong
    if abs(1 - pe) < 1e-12:
        return None  # one class fully dominant -> kappa undefined
    return (po - pe) / (1 - pe)


def get_client():
    from openai import OpenAI
    from dotenv import load_dotenv
    load_dotenv()
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        print("needs OPENAI_API_KEY in .env"); sys.exit(1)
    return OpenAI(api_key=api_key.strip())


def rejudge_once(run, client):
    """One fresh end-to-end verdict, NO cache. Mirrors scorer.judge_run's
    gate-then-LLM flow so the flip rate reflects the real judge, including its
    deterministic Python gates (which never flip) and its LLM layer (which can).
    Returns bool `correct`."""
    collected = run.get("collected", []) or []
    if not collected:
        return False
    if run.get("outcome") != "done":
        return False
    thresholds = scorer.parse_thresholds(run.get("goal", ""))
    if thresholds:
        fields, sources = scorer.extract_fields_and_sources(collected)
        target_domain = scorer._domain(run.get("start_url", ""))
        for name, minval in thresholds.items():
            got = fields.get(name)
            if got is None or got < minval:
                return False
            src = sources.get(name)
            if not src or (target_domain and scorer._domain(src) != target_domain):
                return False
            if scorer._is_listing_url(src):  # r6: item-level grounding, mirrors judge_run
                return False
    else:
        # r7: non-threshold tasks need item-level provenance too (mirrors judge_run)
        target_domain = scorer._domain(run.get("start_url", ""))
        srcs = scorer._item_sources(collected)
        if not srcs:
            return False
        if not any((not target_domain or scorer._domain(s) == target_domain)
                   and not scorer._is_listing_url(s) for s in srcs):
            return False
    answer = " | ".join(str(c) for c in collected)
    resp = client.chat.completions.create(
        model=scorer.JUDGE_MODEL,
        temperature=0,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": scorer.JUDGE_SYSTEM},
            {"role": "user", "content": f"TASK:\n{run.get('goal','')}\n\nANSWER:\n{answer}"},
        ],
    )
    return bool(json.loads(resp.choices[0].message.content).get("correct"))


def run_agreement(gold, runs):
    client = get_client()
    cache = scorer.load_judgments()
    tp = tn = fp = fn = 0
    missing = 0
    rows = []
    for g in gold:
        run = runs.get(g["started_at"])
        if run is None:
            missing += 1
            continue
        human = g["label"] == "correct"
        judge = scorer.judge_run(run, client, cache)["correct"]
        if human and judge:
            tp += 1; tag = "agree CORRECT"
        elif (not human) and (not judge):
            tn += 1; tag = "agree WRONG"
        elif judge and not human:
            fp += 1; tag = "OVER-credit (judge C, human W)"
        else:
            fn += 1; tag = "UNDER-credit (judge W, human C)"
        rows.append((g, human, judge, tag))

    n = tp + tn + fp + fn
    print(f"\nGold labels scored: {n}" + (f"  ({missing} gold rows had no matching run, skipped)" if missing else ""))
    if n == 0:
        print("No labeled runs to score. Run: python labeler.py")
        return

    for g, human, judge, tag in rows:
        flag = " " if tag.startswith("agree") else "*"
        print(f" {flag} human={'C' if human else 'W'} judge={'C' if judge else 'W'}  "
              f"{tag:<32} {(g.get('goal') or '')[:34]}")

    agree = tp + tn
    po = agree / n * 100
    k = cohens_kappa(tp, tn, fp, fn)
    print("\n" + "=" * 56)
    print(f"  raw agreement:   {agree}/{n} = {po:.1f}%")
    print(f"  Cohen's kappa:   " + ("undefined (one class only)" if k is None else f"{k:.3f}  {kappa_label(k)}"))
    print(f"  over-credit:     {fp}   (judge said CORRECT, human said WRONG)")
    print(f"  under-credit:    {fn}   (judge said WRONG, human said CORRECT)")
    print(f"  confusion:       both-C={tp}  both-W={tn}  over={fp}  under={fn}")
    print("=" * 56)


def kappa_label(k):
    if k < 0: return "(worse than chance)"
    if k < 0.20: return "(slight)"
    if k < 0.40: return "(fair)"
    if k < 0.60: return "(moderate)"
    if k < 0.80: return "(substantial)"
    return "(almost perfect)"


def run_flip(gold, runs, k):
    client = get_client()
    flips = 0
    scored = 0
    llm_runs = 0
    for g in gold:
        run = runs.get(g["started_at"])
        if run is None:
            continue
        verdicts = [rejudge_once(run, client) for _ in range(k)]
        scored += 1
        # did this run even reach the LLM? (no thresholds, or thresholds pass)
        reached_llm = run.get("outcome") == "done" and bool(run.get("collected"))
        if reached_llm:
            llm_runs += 1
        unanimous = all(verdicts) or not any(verdicts)
        if not unanimous:
            flips += 1
            print(f"  FLIP {sum(verdicts)}/{k} correct  {(g.get('goal') or '')[:42]}")
    print("\n" + "=" * 56)
    rate = flips / scored * 100 if scored else 0
    print(f"  re-judged {scored} runs x k={k}")
    print(f"  flip rate:  {flips}/{scored} = {rate:.1f}%  (verdict not unanimous)")
    print("  (0% = deterministic judge; >0% = the documented temp=0 noise)")
    print("=" * 56)


def main():
    gold = load_gold()
    if not gold:
        print(f"{gold_path()} is empty. Hand-label first: python labeler.py"
              + (f" --gold {gold_path()}" if gold_path() != "gold.jsonl" else ""))
        return
    runs = load_runs_by_key()

    if "--flip" in sys.argv:
        try:
            k = int(sys.argv[sys.argv.index("--flip") + 1])
        except (ValueError, IndexError):
            k = 3
        run_flip(gold, runs, k)
    else:
        run_agreement(gold, runs)


if __name__ == "__main__":
    main()
