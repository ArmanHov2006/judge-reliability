"""Break the RAYMYLO monoculture: 6 varied amazon.ca queries so no single
top-result repeats. A diverse gold set gives Cohen's kappa real spread to
measure (a monoculture collapses p_e -> 1 -> kappa meaningless). amazon.ca
works from Armenia; bestbuy/sportchek are geo-blocked (EXCLUDED_DOMAINS)."""
import asyncio
from agent_core import run_agent

PRODUCTS = [                       # 6 varied -> top result differs each query
    "stainless steel water bottle", "wireless mechanical keyboard",
    "cast iron skillet", "noise cancelling over-ear headphones",
    "yoga mat", "electric kettle",
]
# Thresholds force a real CORRECT/WRONG mix (not every product clears 200
# reviews + 4.5 stars), which is exactly the label variety kappa needs.
GOAL = ("On amazon.ca, find a {p} and report the product name, price, rating, and "
        "number of reviews. Choose the one with the best reviews. It must have at "
        "least 200 reviews and a rating of 4.5 stars or higher.")
TASK_VERSION = "amazon-v3-diverse"


async def main():
    for p in PRODUCTS:
        for _ in range(2):                       # ~12 runs total
            await run_agent(GOAL.format(p=p), "https://www.amazon.ca",
                            task_version=TASK_VERSION)


if __name__ == "__main__":
    asyncio.run(main())
