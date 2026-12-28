"""Chapter 1: one support question, answered in three ways."""
import asyncio
import re

from harness.agent import arun
from harness.messages import Message, Transcript
from harness.tools.decorator import tool
from harness.tools.selector import ToolCatalog
from workshop import model, say, use

QUESTION = "Where is my order 1042?"


@tool(side_effects={"read"})
def order_status(order_id: str) -> str:
    """Look up where an order is."""
    return {"1042": "shipped, arrives on Friday"}.get(order_id, "no such order")


async def single_call(llm) -> str:
    """The model answers from what it knows. It does not know the order."""
    prompt = Transcript(messages=[Message.user_text(QUESTION)])
    return (await llm.acomplete(prompt, tools=[])).text


async def workflow(llm) -> str:
    """Our code decides the steps. The model only writes the reply."""
    order_id = re.search(r"\d+", QUESTION).group()
    facts = order_status.run(order_id=order_id)
    prompt = Transcript(messages=[Message.user_text(f"{QUESTION}\nStatus: {facts}")])
    return (await llm.acomplete(prompt, tools=[])).text


async def agent(llm) -> str:
    """The model decides the steps."""
    return (await arun(llm, ToolCatalog([order_status]), QUESTION)).summary


def brain(seen):
    if "Friday" in seen.last or "Friday" in seen.user[0]:
        return say("Your order has shipped and arrives on Friday.")
    if "order_status" in seen.tools:
        return use("order_status", order_id="1042")
    return say("Please check the tracking link in your confirmation email.")


async def main():
    for approach in (single_call, workflow, agent):
        calls = 0

        def counted(seen):
            nonlocal calls
            calls += 1
            return brain(seen)

        answer = await approach(model(counted))
        print(f"{approach.__name__:12} {calls} model call(s)  {answer}")


asyncio.run(main())
