"""Label CLI — the ONLY source of ground truth in this eval.

Labels are typed in at this prompt. The judge never sees these labels; these labels
judge the judge. Claude must NOT run this to fill gold.jsonl — a judge graded
by a judge is circular and voids the measurement (see HANDOFF.md HARD GATE).

What it does:
  - Pulls runs the judge actually has to *think* about: outcome 'done' WITH a
    collected answer. Non-done runs the judge auto-fails (no commit = not
    correct); labeling those just pads agreement % with free agreements and
    lies to Cohen's kappa. So we label the contested stratum only.
  - Shows goal + start_url + collected answer. Hides the judge's verdict on
    purpose — seeing it would anchor the labeler and void the comparison.
  - Appends one JSON line per label to gold.jsonl, keyed by started_at (unique
    per run, the same identity the scorer's judge cache uses).
  - Resumable: re-running skips runs already in gold.jsonl.

Usage:
  python labeler.py            # label up to 20 unlabeled runs
  python labeler.py -n 30      # label up to 30
  python labeler.py --all      # include non-done runs too (not recommended)

Keys while labeling:  c=correct   w=wrong   s=skip   u=undo last   q=save+quit
"""
import json
import os
import random
import sys

import scorer  # stdlib-only at import time; reuse threshold parsing

RUNS = "runs.jsonl"
GOLD = "gold.jsonl"
SEED = 42  # deterministic sample order — same 20 runs every fresh run

# The rubric you grade against. Stamped onto every label so a future g2
# re-label can't be silently mixed into a g1 gold (parallels run code_version).
GOLD_RUBRIC = "GOLD_RUBRIC.md"
GOLD_RUBRIC_VERSION = "g2"   # g1->g2 2026-06-25: R4 relaxed to listing-level (see GOLD_RUBRIC.md)

# Keep consistent with scorer.py: these fixtures are unreachable from Armenia,
# not agent failures, so they are not labelable signal either.
EXCLUDED_DOMAINS = ("bestbuy.ca",)


def load_runs():
    runs = []
    with open(RUNS, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                runs.append(json.loads(line))
    return runs


def load_gold_keys():
    keys = set()
    if os.path.exists(GOLD):
        with open(GOLD, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    keys.add(json.loads(line)["started_at"])
    return keys


def labelable(run, include_all):
    if any(d in (run.get("start_url") or "") for d in EXCLUDED_DOMAINS):
        return False
    if include_all:
        return True
    # contested stratum: agent committed AND collected something
    return run.get("outcome") == "done" and bool(run.get("collected"))


# field name varies across agent versions -> map any alias to one slot
_ALIASES = {
    "name": ("name", "product_name", "product", "title"),
    "price": ("price",),
    "rating": ("rating", "stars"),
    "reviews": ("reviews", "review_count", "reviews_count", "num_reviews"),
    "source": ("source_url", "source", "url"),
}


def _as_obj(c):
    """A collected item as a dict if it is one (or a JSON object string), else None."""
    if isinstance(c, dict):
        return c
    if isinstance(c, str) and c.strip().startswith("{"):
        try:
            return json.loads(c)
        except Exception:
            return None
    return None


def render_collected(collected):
    """Print every field the agent collected, broken out: name / price / rating /
    reviews / source. Structured items get a labeled block; prose items print raw
    (the info is already inline). Shows raw too so nothing is hidden."""
    if not collected:
        print("  (nothing collected)")
        return
    for c in collected:
        obj = _as_obj(c)
        if obj is None:
            print("  - " + str(c))
            continue
        picked = {}
        for slot, keys in _ALIASES.items():
            for k in obj:
                if k.lower() in keys and slot not in picked:
                    picked[slot] = obj[k]
        for slot in ("name", "price", "rating", "reviews", "source"):
            if slot in picked:
                print(f"    {slot:<8}: {picked[slot]}")
        # surface any field that didn't map to a known slot
        extra = {k: v for k, v in obj.items()
                 if not any(k.lower() in keys for keys in _ALIASES.values())}
        if extra:
            print(f"    other   : {json.dumps(extra, ensure_ascii=False)}")


def prompt(i, n, run):
    print("\n" + "=" * 72)
    print(f"[{i}/{n}]  task={run.get('task_id') or '?'}  "
          f"ver={run.get('code_version') or '?'}  outcome={run.get('outcome')}")
    print(f"start_url: {run.get('start_url') or '(none)'}")
    print("-" * 72)
    print("GOAL:")
    print("  " + (run.get("goal") or "(none)"))
    thr = scorer.parse_thresholds(run.get("goal") or "")
    if thr:
        bar = "  ".join(f"{k}>={v:g}" for k, v in thr.items())
        print(f"  hard thresholds parsed: {bar}")
    print("\nCOLLECTED ANSWER:")
    render_collected(run.get("collected"))
    print("-" * 72)
    print("Does the answer satisfy EVERY hard requirement in the goal?")
    while True:
        ans = input("  [c]orrect  [w]rong  [s]kip  [u]ndo  [q]uit > ").strip().lower()
        if ans in ("c", "w", "s", "u", "q"):
            return ans
        print("  enter one of: c w s u q")


def _opt(flag):
    """Value following `flag` in argv, or None."""
    if flag in sys.argv:
        try:
            return sys.argv[sys.argv.index(flag) + 1]
        except IndexError:
            return None
    return None


def main():
    global GOLD
    include_all = "--all" in sys.argv
    n_target = 20
    if "-n" in sys.argv:
        try:
            n_target = int(sys.argv[sys.argv.index("-n") + 1])
        except (ValueError, IndexError):
            print("-n needs a number"); return

    # --gold FILE: write to a separate gold set (keeps the legacy "before" gold
    # intact for the before/after kappa story). --version V: only pool runs from
    # that agent code_version, so a v9 gold set isn't contaminated by legacy runs.
    gold_file = _opt("--gold")
    if gold_file:
        GOLD = gold_file
    want_version = _opt("--version")
    # --task T: only pool runs with that task_version (independent of code_version),
    # so a diverse-query gold set isolates only the new runs from run_diverse.py.
    want_task = _opt("--task")

    runs = load_runs()
    done_keys = load_gold_keys()


    tuned_on = {json.loads(l)["started_at"] for l in open("gold_g1.jsonl", encoding="utf-8") if l.strip()}
    done_keys = done_keys | tuned_on
    def in_pool(r):
        if not labelable(r, include_all):
            return False
        if r.get("started_at") in done_keys:
            return False
        if want_version and r.get("code_version") != want_version:
            return False
        if want_task and r.get("task_version") != want_task:
            return False
        return True

    pool = [r for r in runs if in_pool(r)]
    random.Random(SEED).shuffle(pool)
    batch = pool[:n_target]

    vtag = f" (version={want_version})" if want_version else ""
    if not batch:
        print(f"Nothing left to label{vtag}. {GOLD} has {len(done_keys)} labels.")
        return

    print(f"Rubric: {GOLD_RUBRIC} ({GOLD_RUBRIC_VERSION}). "
          "P0 pre-pass FIRST: [s]kip non-agent faults + near-dups, THEN run R1..R7.")
    print(f"{GOLD}: {len(done_keys)} existing labels. "
          f"{len(pool)} unlabeled in pool{vtag} -- labeling up to {len(batch)} now.")

    written = []  # gold records appended this session, for undo
    i = 0
    while i < len(batch):
        run = batch[i]
        ans = prompt(i + 1, len(batch), run)
        if ans == "q":
            break
        if ans == "s":
            i += 1
            continue
        if ans == "u":
            if not written:
                print("  nothing to undo this session."); continue
            last = written.pop()
            _rewrite_gold_without(last["started_at"])
            print(f"  undid label for {last['started_at']}")
            i = max(0, i - 1)
            continue
        rec = {
            "started_at": run.get("started_at"),
            "task_id": run.get("task_id"),
            "code_version": run.get("code_version"),
            "outcome": run.get("outcome"),
            "goal": run.get("goal"),
            "start_url": run.get("start_url"),
            "collected": run.get("collected"),
            "label": "correct" if ans == "c" else "wrong",
            "labeled_by": "human",
            "gold_rubric_version": GOLD_RUBRIC_VERSION,
        }
        with open(GOLD, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        written.append(rec)
        i += 1

    total = len(load_gold_keys())
    print(f"\nSaved. {GOLD} now has {total} labels "
          f"(+{len(written)} this session).")
    score_cmd = f"python score_gold.py --gold {GOLD}" if GOLD != "gold.jsonl" else "python score_gold.py"
    if total < 15:
        print(f"FLOOR is 15 -- {15 - total} more to go.")
    elif total < 20:
        print(f"Hit FLOOR (15). TARGET is 20 -- {20 - total} more.")
    else:
        print(f"Hit TARGET (20+). Next: {score_cmd}")


def _rewrite_gold_without(started_at):
    if not os.path.exists(GOLD):
        return
    kept = []
    with open(GOLD, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and json.loads(line)["started_at"] != started_at:
                kept.append(line)
    with open(GOLD, "w", encoding="utf-8") as f:
        for line in kept:
            f.write(line + "\n")


if __name__ == "__main__":
    main()
