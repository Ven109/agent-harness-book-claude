"""Chapter 19: pull one lever after the other, always for a whole session."""
from dataclasses import dataclass, replace

from harness.cost.pricing import Usage, price_for


# snippet: session
@dataclass(frozen=True)
class Session:
    turns: int = 40
    start: int = 15_000        # system prompt and tools
    per_turn: int = 2_500      # tool results added on every turn
    output: int = 900          # per turn, thinking included
    cached: bool = False
    model: str = "claude-opus-5-6"

    def cost(self) -> float:
        price, total, before = price_for(self.model), 0.0, 0
        for turn in range(self.turns):
            prompt = self.start + turn * (self.per_turn + self.output)
            read = before if self.cached else 0
            write = prompt - read if self.cached else 0
            total += price.cost(Usage(prompt, self.output, read, write))
            before = prompt
        return total
# endsnippet


now = Session()
print(f"{'today':34}${now.cost():6.2f}")
for label, change in [
    ("1 repair the cache", {"cached": True}),
    ("2 fewer turns: 40 to 28", {"turns": 28}),
    ("3 smaller results: 2,500 to 1,500", {"per_turn": 1_500}),
    ("4 lower effort: 900 to 550 output", {"output": 550}),
    ("5 Sonnet instead of Opus", {"model": "claude-sonnet-5-6"}),
]:
    before, now = now.cost(), replace(now, **change)
    print(f"{label:34}${now.cost():6.2f}  {now.cost() / before - 1:+.0%}")

print("\nthe same changes, each on its own after the cache is repaired")
base = Session(cached=True)
for label, change in [("30% fewer turns", {"turns": 28}),
                      ("30% smaller results", {"per_turn": 1_750}),
                      ("30% less output", {"output": 630})]:
    print(f"  {label:22}{replace(base, **change).cost() / base.cost() - 1:+.0%}")

print("\nswitching to Sonnet for the last 5 of 40 turns")
stay = base.cost() - replace(base, turns=35).cost()
context = base.start + 35 * (base.per_turn + base.output)
sonnet, switch, read = price_for("claude-sonnet-5-6"), 0.0, 0
for turn in range(5):
    prompt = context + turn * (base.per_turn + base.output)
    switch += sonnet.cost(Usage(prompt, base.output, read, prompt - read))  # cold cache at first
    read = prompt
print(f"  stay on Opus ${stay:.2f}, switch ${switch:.2f}")
