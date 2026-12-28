from dataclasses import replace

import pytest
from harness.permissions.manager import PermissionManager, by_side_effect
from harness.providers.base import accumulate
from harness.providers.local import LocalProvider
from harness.providers.mock import MockProvider
from harness.messages import Message, TextBlock, ToolCall
from harness.tools.decorator import tool
from harness.tools.gateway import tool_gateway
from harness.tools.registry import ToolRegistry
from harness.tools.selector import ToolCatalog
from harness.tools.std import calc, edit_lines
from helpers import calls


def make(name, effects=("read",)):
    @tool(side_effects=set(effects))
    def fn(x: str = "") -> str:
        """Do something with x."""
        return f"{name}:{x}"
    return replace(fn, name=name, description=f"{name} things")


def test_local_provider_constructs():
    assert LocalProvider(client=object()).max_output_tokens == 4096


def test_small_catalog_offers_every_tool():
    assert ToolCatalog([calc]).select("calc 2+2") == [calc]


def test_selection_is_in_catalog_order():
    catalog = ToolCatalog([make(n) for n in ["zeta", "alpha", "mid", "beta", "gamma", "delta"]])
    a = catalog.select("alpha zeta", k=3, must_include={"delta"})
    b = catalog.select("zeta alpha", k=3, must_include={"delta"})
    assert [t.name for t in a] == [t.name for t in b] == ["zeta", "alpha", "delta"]


def test_edit_lines_append_without_final_newline(tmp_path):
    f = tmp_path / "f.txt"
    f.write_text("a\nb")
    edit_lines.run(path=str(f), start_line=3, end_line=2, replacement="c\n")
    assert f.read_text() == "a\nb\nc\n"


@pytest.mark.parametrize("expr", ["9**9**9", "2**99999", "1<<999999999", "'a'*9", "__import__('os')"])
def test_calc_rejects_dangerous_input(expr):
    with pytest.raises(Exception):
        calc.run(expression=expr)


def test_calc_still_calculates():
    assert calc.run(expression="2**10 + 1") == "1025"


async def test_text_next_to_tool_calls_survives():
    provider = MockProvider([calls(("1", "calc", {"expression": "1"}), text="Let me check.")])
    response = await accumulate(provider.astream(None, []))
    assert response.text == "Let me check."
    message = Message.from_assistant_response(response)
    assert [type(b) for b in message.blocks] == [TextBlock, ToolCall]


async def test_gateway_asks_for_permission_under_the_real_name():
    danger = make("wipe_disk", ("mutate",))
    asked = []

    def human(request):
        asked.append(request.tool_name)
        return "deny"

    inner = ToolRegistry([danger, calc], permission_manager=PermissionManager(by_side_effect(), human))
    outer = ToolRegistry(tool_gateway(ToolCatalog([danger, calc]), inner))
    denied = await outer.adispatch("call_tool", {"name": "wipe_disk", "arguments": {}}, "1")
    allowed = await outer.adispatch("call_tool", {"name": "calc", "arguments": {"expression": "1+1"}}, "2")
    assert denied.is_error and "permission denied" in denied.content
    assert allowed.content == "2"
    assert asked == ["wipe_disk"]
