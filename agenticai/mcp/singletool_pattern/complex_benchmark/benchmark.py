import asyncio
import time
from llama_index.core import Settings
from llama_index.core.agent import FunctionAgent
from llama_index.core.agent.workflow import AgentOutput, ToolCall, ToolCallResult
from llama_index.core.callbacks import CallbackManager, TokenCountingHandler
from llama_index.llms.openai_like import OpenAILike
from llama_index.tools.mcp import BasicMCPClient, McpToolSpec


PROMPT = (
    "Build a synthetic dataset of 120 users with these exact distributions (use seed 1337): "
    "Locales: 15 Japanese (ja_JP), 20 Spaniards (es_ES), 25 Germans (de_DE), "
    "15 French (fr_FR), 25 Brazilians (pt_BR), 20 Italians (it_IT). "
    "Gender: 55 female, 55 male, 10 non_binary. "
    "Eye color: 40 blue, 50 brown, 20 green, 10 hazel. "
    "Hair color: 45 black, 35 brown, 25 blonde, 15 red. "
    "Height (cm): 15 at 192, 40 at 178, 45 at 165, 20 at 148. "
    "Age brackets: 30 in 18-25, 45 in 26-40, 30 in 41-60, 15 in 61-80. "
    "Validate all locales, apply every attribute distribution, and return the verified summary plus 5 sample users."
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
    last_summary = ""
    start = time.perf_counter()

    try:
        handler = agent.run(PROMPT, max_iterations=30)
        async for ev in handler.stream_events():
            if isinstance(ev, AgentOutput):
                llm_steps += 1
            elif isinstance(ev, ToolCall):
                tool_calls += 1
            elif isinstance(ev, ToolCallResult):
                out_text = str(ev.tool_output)
                if '"samples":' in out_text:
                    last_summary = out_text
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
        "last_summary": last_summary,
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

    multi = await run_case("8 tools (multi-tool)", "http://127.0.0.1:8031/mcp", token_counter)
    single = await run_case("1 tool  (single-tool)", "http://127.0.0.1:8020/mcp", token_counter)

    print("\n" + "=" * 86)
    print("COMPLEX 120-USER COHORT — 6 Locales × 6 Attributes (qwen3.5-4b, FunctionAgent)")
    print("=" * 86)
    for r in (multi, single):
        print(
            f"- {r['label']}: {r['elapsed_s']:.2f}s | "
            f"{r['llm_steps']} LLM steps | {r['tool_calls']} tool calls "
            f"({r['tool_errors']} errors) | {r['total_tokens']} tokens "
            f"(in={r['prompt_tokens']}, out={r['completion_tokens']}) | status={r['status']}"
        )

    print("\n--- 8-tool response ---\n" + multi["response"][:1200])
    print("\n--- 1-tool response ---\n" + single["response"][:1200])


if __name__ == "__main__":
    asyncio.run(main())
