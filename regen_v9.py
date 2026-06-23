"""Regenerate the eval dataset under the current agent (v9-grounded-evidence).

The judge-reliability measurement (BASELINE.md, 06-23) was run against a
legacy-dominated dataset: the gold set's runs predate provenance, so the
provenance gate failed them wholesale and kappa cratered to 0.065. To re-measure
honestly we need runs from the GROUNDED agent — every numeric claim verified
present on the page at capture time.

Runs each reachable task N times, appending to runs.jsonl with a task_version
tag. Errors (geo-timeouts from Armenia on the Canadian sites, etc.) are caught
and skipped so one bad fixture doesn't abort the batch — the scorer excludes
infra crashes anyway.

  python regen_v9.py            # default reps per task
  python regen_v9.py -n 10      # override amazon reps (the others scale with it)
"""
import asyncio
import sys

from agent_core import run_agent, CODE_VERSION
import run5_amazon as amazon
import run2_sportchek as sportchek
import run3_canadiantire as canadiantire
import run4_cbcnews as cbc

# (start_url, goal, task_version, reps). amazon is the most-iterated, data-rich
# task -> more reps so the labelable pool is amazon-heavy where the judge does
# real threshold work. The Canadian sites are flaky from Armenia; fewer reps.
AMAZON_REPS = int(sys.argv[sys.argv.index("-n") + 1]) if "-n" in sys.argv else 8


def tasks():
    return [
        (amazon.START_URL, amazon.GOAL, amazon.TASK_VERSION, AMAZON_REPS),
        (sportchek.START_URL, sportchek.GOAL, "sportchek-v1", 4),
        (canadiantire.START_URL, canadiantire.GOAL, "canadiantire-v1", 4),
        (cbc.START_URL, cbc.GOAL, "cbc-v1", 4),
    ]


async def main():
    print(f"Regenerating dataset under {CODE_VERSION}.")
    done = errored = 0
    for url, goal, tv, reps in tasks():
        for i in range(reps):
            print(f"\n##### {tv}  rep {i + 1}/{reps} #####")
            try:
                await run_agent(goal, url, task_version=tv)
                done += 1
            except Exception as e:
                errored += 1
                print(f"  run errored (continuing): {str(e)[:120]}")
    print(f"\nBatch complete: {done} runs appended, {errored} errored/skipped.")
    print("Next: python labeler.py --version "
          f"{CODE_VERSION} --gold gold_v9.jsonl")


if __name__ == "__main__":
    asyncio.run(main())
