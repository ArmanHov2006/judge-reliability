"""Batch 2 — 6 MORE products to push the diverse gold past the 15-label floor.
Same TASK_VERSION as run_diverse.py ("amazon-v3-diverse") so labeler --task pools
both batches into one ~16-done set. New products = no dup with batch 1."""
import asyncio
from agent_core import run_agent

PRODUCTS = [                       # all distinct from batch 1
    "monitor stand", "electric toothbrush", "LED desk lamp",
    "laptop backpack", "ceramic frying pan", "running shoes",
]
GOAL = ("On amazon.ca, find a {p} and report the product name, price, rating, and "
        "number of reviews. Choose the one with the best reviews. It must have at "
        "least 200 reviews and a rating of 4.5 stars or higher.")
TASK_VERSION = "amazon-v3-diverse"


async def main():
    for p in PRODUCTS:
        for _ in range(2):                       # ~12 runs -> ~8 more done
            await run_agent(GOAL.format(p=p), "https://www.amazon.ca",
                            task_version=TASK_VERSION)


if __name__ == "__main__":
    asyncio.run(main())
