"""Chapter 21: is the new version worse, or was it just a bad day?"""
import random

from harness.evals.compare import compare, in_canary
import workshop  # noqa: F401

TASKS = [f"task-{i}" for i in range(200)]
rng = random.Random(21)
difficulty = {task: rng.random() for task in TASKS}


def run_suite(quality):
    """Simulated: easy tasks almost always pass, hard ones almost never."""
    return {t: rng.random() < min(0.98, max(0.02, quality + 0.9 * (0.5 - difficulty[t]))) for t in TASKS}


def verdict(old, new):
    result = compare(old, new)
    if result.p_value >= 0.05:
        return result, "no difference shown"
    return result, "better" if result.better > result.worse else "WORSE, do not ship"


old = run_suite(0.70)
candidates = {
    "old version again": run_suite(0.70),
    "shorter system prompt": run_suite(0.67),
    "lower effort": run_suite(0.52),
}
print(f"{'':24}{'passed':>7}{'better':>8}{'worse':>7}{'p':>8}")
print(f"{'old version':24}{sum(old.values()):>7}")
for name, new in candidates.items():
    result, text = verdict(old, new)
    print(f"{name:24}{sum(new.values()):>7}{result.better:>8}{result.worse:>7}"
          f"{result.p_value:>8.3f}  {text}")

users = [f"user-{i}" for i in range(10_000)]
five = {u for u in users if in_canary(u, "2.1", 5)}
twenty = {u for u in users if in_canary(u, "2.1", 20)}
print(f"\n5% rollout reaches {len(five)} of {len(users)} users, 20% reaches {len(twenty)}")
print("everyone from the first group stays in:", five <= twenty)
