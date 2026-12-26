import asyncio
import time
from llama_index.core import Settings
from llama_index.core.agent import FunctionAgent
from llama_index.core.agent.workflow import AgentInput, AgentOutput, ToolCall, ToolCallResult
from llama_index.core.callbacks import CallbackManager, TokenCountingHandler
from llama_index.llms.openai_like import OpenAILike
from llama_index.tools.mcp import BasicMCPClient, McpToolSpec


PROMPT_DIRECT = (
    "Do BOTH of the following tasks using the available tools: "
    "1) From GitHub (owner='PrefectHQ', repo='fastmcp'): fetch repository metadata (get_repo), "
    "programming languages (get_languages), and latest release (get_latest_release). "
    "2) From Cohort (seed=42): validate locales ['ja_JP', 'es_ES', 'de_DE'], add 10 users for each locale "
    "(30 total), assign genders {'female': 15, 'male': 15}, assign eye colors {'blue': 15, 'brown': 15}, "
    "assign hair colors {'black': 15, 'blonde': 15}, assign heights {'178': 15, '165': 15}, "
    "assign age brackets {'18-25': 15, '26-40': 15}, and call get_cohort_summary. "
    "Present a concise combined report with exact numbers."
)

PROMPT_GATEWAY = (
    "In ONE execute_plan call using BOTH upstream MCPs (github and cohort), do the following: "
    "1) From GitHub (owner='PrefectHQ', repo='fastmcp'): fetch repository metadata (github.get_repo), "
    "programming languages (github.get_languages), and latest release (github.get_latest_release). "
    "2) From Cohort (seed=42): validate locales ['ja_JP', 'es_ES', 'de_DE'], add 10 users for each locale "
    "(30 total), assign genders {'female': 15, 'male': 15}, assign eye colors {'blue': 15, 'brown': 15}, "
    "assign hair colors {'black': 15, 'blonde': 15}, assign heights {'178': 15, '165': 15}, "
    "assign age brackets {'18-25': 15, '26-40': 15}, and call cohort.get_cohort_summary. "
    "Use return_mode='all' so you receive both the GitHub data and the cohort summary, then present a concise combined report."
)


async def run_case(label: str, mcp_urls: list[str], prompt: str, token_counter: TokenCountingHandler) -> dict:
    mcp_tools = []
    for url in mcp_urls:
        client = BasicMCPClient(command_or_url=url)
        tool_spec = McpToolSpec(client=client)
        mcp_tools.extend(await tool_spec.to_tool_list_async())

    agent = FunctionAgent(tools=mcp_tools, verbose=False)
    token_counter.reset_counts()

    llm_steps = 0
    tool_calls = 0
    tool_errors = 0
    status = "ok"
    llm_ms = []
    tool_ms = []
    phase_t0 = time.perf_counter_ns()
    tool_t0 = {}
    run_t0 = time.perf_counter_ns()

    try:
        handler = agent.run(prompt, max_iterations=25)
        async for ev in handler.stream_events():
            now = time.perf_counter_ns()
            if isinstance(ev, AgentInput):
                phase_t0 = now
            elif isinstance(ev, AgentOutput):
                llm_steps += 1
                llm_ms.append((now - phase_t0) / 1e6)
            elif isinstance(ev, ToolCall):
                tool_calls += 1
                tool_t0[ev.tool_id] = now
            elif isinstance(ev, ToolCallResult):
                t0 = tool_t0.pop(ev.tool_id, now)
                tool_ms.append((now - t0) / 1e6)
                out = str(ev.tool_output)
                if (
                    '"status":"validation_failed"' in out
                    or '"status":"failed"' in out
                    or '"error":' in out
                    or getattr(ev.tool_output, "is_error", False)
                ):
                    tool_errors += 1
        await handler
    except Exception as e:
        status = f"error: {type(e).__name__}"

    elapsed_s = (time.perf_counter_ns() - run_t0) / 1e9
    return {
        "label": label,
        "tools_exposed": len(mcp_tools),
        "status": status,
        "elapsed_s": elapsed_s,
        "llm_steps": llm_steps,
        "llm_total_s": sum(llm_ms) / 1000.0,
        "llm_steps_s": [round(x / 1000.0, 2) for x in llm_ms],
        "tool_calls": tool_calls,
        "tool_total_ms": sum(tool_ms),
        "tool_errors": tool_errors,
        "prompt_tokens": token_counter.prompt_llm_token_count,
        "completion_tokens": token_counter.completion_llm_token_count,
        "total_tokens": token_counter.total_llm_token_count,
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

    direct = await run_case(
        "18 tools (2 MCPs direct)",
        ["http://127.0.0.1:8041/mcp", "http://127.0.0.1:8031/mcp"],
        PROMPT_DIRECT,
        token_counter,
    )
    gateway = await run_case(
        "1 tool   (Plan Gateway)",
        ["http://127.0.0.1:8050/mcp"],
        PROMPT_GATEWAY,
        token_counter,
    )

    print("\n" + "=" * 102)
    print("MIXED 2-MCP COMPARISON — GitHub (10 tools) + Cohort (8 tools) = 18 tools (qwen3.5-4b, FunctionAgent)")
    print("=" * 102)
    for r in (direct, gateway):
        llm_pct = (r["llm_total_s"] / r["elapsed_s"] * 100) if r["elapsed_s"] else 0.0
        print(
            f"- {r['label']:<24}: {r['elapsed_s']:6.2f}s "
            f"(LLM={r['llm_total_s']:.2f}s [{llm_pct:.1f}%] steps={r['llm_steps_s']}, "
            f"MCP={r['tool_total_ms']:.0f}ms) | "
            f"{r['tool_calls']:2d} calls ({r['tool_errors']} errs) | "
            f"{r['total_tokens']:5d} tok (in={r['prompt_tokens']}, out={r['completion_tokens']}) | {r['status']}"
        )


if __name__ == "__main__":
    asyncio.run(main())
