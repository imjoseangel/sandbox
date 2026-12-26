import asyncio
import time
from llama_index.core import Settings
from llama_index.core.agent import FunctionAgent
from llama_index.core.agent.workflow import AgentInput, AgentOutput, ToolCall, ToolCallResult
from llama_index.core.callbacks import CallbackManager, TokenCountingHandler
from llama_index.llms.openai_like import OpenAILike
from llama_index.tools.mcp import BasicMCPClient, McpToolSpec


PROMPT_DIRECT = (
    "Complete ALL THREE tasks using the available MCP tools: "
    "1) Context7 docs: resolve the library ID for 'fastmcp' (query: 'FastMCP custom_route') "
    "and then query its docs for 'custom_route' usage. "
    "2) GitHub (owner='PrefectHQ', repo='fastmcp'): fetch repository metadata (get_repo), "
    "programming languages (get_languages), and latest release (get_latest_release). "
    "3) Cohort (seed=42): validate locales ['ja_JP', 'es_ES'], add 5 users per locale (10 total), "
    "assign genders {'female': 5, 'male': 5}, eye colors {'blue': 5, 'brown': 5}, "
    "hair colors {'black': 5, 'blonde': 5}, heights {'178': 5, '165': 5}, "
    "age brackets {'18-25': 5, '26-40': 5}, and call get_cohort_summary. "
    "Return a concise combined report with exact numbers and a 2-sentence summary of custom_route."
)

PROMPT_CONDUCTOR = (
    "Complete ALL THREE tasks using execute_plan across all 3 upstream MCPs (context7, github, cohort). "
    "Use return_mode='all' so you get all outputs. "
    "1) Context7 docs: call context7.resolve-library-id for libraryName='fastmcp' (query='FastMCP custom_route'), "
    "then call context7.query-docs with the resolved libraryId for query='custom_route'. "
    "2) GitHub (owner='PrefectHQ', repo='fastmcp'): call github.get_repo, github.get_languages, and github.get_latest_release. "
    "3) Cohort (seed=42): call cohort.validate_locales(['ja_JP', 'es_ES']), cohort.add_users_for_locale (5 each), "
    "cohort.assign_genders({'female': 5, 'male': 5}), cohort.assign_eye_colors({'blue': 5, 'brown': 5}), "
    "cohort.assign_hair_colors({'black': 5, 'blonde': 5}), cohort.assign_heights({'178': 5, '165': 5}), "
    "cohort.assign_age_brackets({'18-25': 5, '26-40': 5}), and cohort.get_cohort_summary. "
    "Return a concise combined report with exact numbers and a 2-sentence summary of custom_route."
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
    response_text = ""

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
        response_text = str(await handler)
    except Exception as e:
        status = f"error: {type(e).__name__}"
        response_text = str(e)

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

    direct = await run_case(
        "20 tools (3 MCPs direct)",
        [
            "https://mcp.context7.com/mcp",
            "http://127.0.0.1:8041/mcp",
            "http://127.0.0.1:8031/mcp",
        ],
        PROMPT_DIRECT,
        token_counter,
    )
    conductor = await run_case(
        "MCP Conductor (3 MCPs)",
        ["http://127.0.0.1:8050/mcp"],
        PROMPT_CONDUCTOR,
        token_counter,
    )

    print("\n" + "=" * 105)
    print("3-MCP BENCHMARK — Context7 (2) + GitHub (10) + Cohort (8) = 20 Tools (qwen3.5-4b, FunctionAgent)")
    print("=" * 105)
    for r in (direct, conductor):
        llm_pct = (r["llm_total_s"] / r["elapsed_s"] * 100) if r["elapsed_s"] else 0.0
        print(
            f"- {r['label']:<24}: {r['elapsed_s']:6.2f}s "
            f"(LLM={r['llm_total_s']:.2f}s [{llm_pct:.1f}%] steps={r['llm_steps_s']}, "
            f"MCP={r['tool_total_ms']:.0f}ms) | "
            f"{r['tool_calls']:2d} calls ({r['tool_errors']} errs) | "
            f"{r['total_tokens']:5d} tok (in={r['prompt_tokens']}, out={r['completion_tokens']}) | {r['status']}"
        )

    print("\n--- Conductor response (first 700 chars) ---\n" + conductor["response"][:700])


if __name__ == "__main__":
    asyncio.run(main())
