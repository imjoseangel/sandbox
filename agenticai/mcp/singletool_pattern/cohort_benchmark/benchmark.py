import asyncio
import time
from llama_index.core import Settings
from llama_index.core.agent import FunctionAgent
from llama_index.core.agent.workflow import AgentOutput, ToolCall, ToolCallResult
from llama_index.core.callbacks import CallbackManager, TokenCountingHandler
from llama_index.llms.openai_like import OpenAILike
from llama_index.tools.mcp import BasicMCPClient, McpToolSpec


PROMPT = (
    "Generate 50 synthetic users with these exact characteristics (use seed 42): "
    "10 Japanese (ja_JP), 5 Spaniards (es_ES), and 35 Americans (en_US); "
    "all 50 have blue eyes; "
    "10 women (female) and 40 men (male); "
    "heights: 10 tall (190 cm), 30 medium (163 cm), and 10 short (140 cm). "
    "Validate the locales, build the 50-user dataset with all attributes applied, and summarize the result."
)


async def run_case(label: str, mcp_url: str, token_counter: TokenCountingHandler) -> dict:
    client = BasicMCPClient(command_or_url=mcp_url)
    tool_spec = McpToolSpec(client=client)
    mcp_tools = await tool_spec.to_tool_list_async()

    agent = FunctionAgent(tools=mcp_tools, verbose=False)
    token_counter.reset_counts()

    llm_steps = 0
    tool_calls = 0
    tool_errors = 0
    status = "ok"
    response_text = ""
    start = time.perf_counter()

    try:
        handler = agent.run(PROMPT, max_iterations=25)
        async for ev in handler.stream_events():
            if isinstance(ev, AgentOutput):
                llm_steps += 1
            elif isinstance(ev, ToolCall):
                tool_calls += 1
            elif isinstance(ev, ToolCallResult):
                out_text = str(ev.tool_output)
                if (
                    getattr(ev.tool_output, "is_error", False)
                    or '"error":' in out_text
                    or "validation error" in out_text.lower()
                ):
                    tool_errors += 1
        response = await handler
        response_text = str(response)
    except Exception as e:
        status = f"error: {type(e).__name__}"
        response_text = str(e)

    elapsed_s = time.perf_counter() - start
    return {
        "label": label,
        "tools_exposed": len(mcp_tools),
        "status": status,
        "elapsed_s": elapsed_s,
        "llm_steps": llm_steps,
        "tool_calls": tool_calls,
        "tool_errors": tool_errors,
        "prompt_tokens": token_counter.prompt_llm_token_count,
        "completion_tokens": token_counter.completion_llm_token_count,
        "total_tokens": token_counter.total_llm_token_count,
        "response": response_text,
    }


async def main():
    token_counter = TokenCountingHandler()
    Settings.callback_manager = CallbackManager([token_counter])
    Settings.llm = OpenAILike(
        model="qwen3.5-4b",
        api_base="http://127.0.0.1:1234/v1",
        api_key="lm-studio",
        is_chat_model=True,
        is_function_calling_model=True,
        context_window=16384,
        temperature=0.0,
    )

    multi = await run_case("5 tools (multi-tool)", "http://127.0.0.1:8011/mcp", token_counter)
    single = await run_case("1 tool  (single-tool)", "http://127.0.0.1:8010/mcp", token_counter)

    print("\n" + "=" * 80)
    print("SIMPLE COMPARISON — 50-User Multi-Attribute Cohort (qwen3.5-4b)")
    print("=" * 80)
    for r in (multi, single):
        print(
            f"- {r['label']}: {r['elapsed_s']:.2f}s | "
            f"{r['llm_steps']} LLM steps | {r['tool_calls']} tool calls "
            f"({r['tool_errors']} errors) | {r['total_tokens']} tokens "
            f"(in={r['prompt_tokens']}, out={r['completion_tokens']}) | status={r['status']}"
        )

    print("\n--- 5-tool response ---\n" + multi["response"][:800])
    print("\n--- 1-tool response ---\n" + single["response"][:800])


if __name__ == "__main__":
    asyncio.run(main())
