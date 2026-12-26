import asyncio
import os
import time
from llama_index.core import Settings
from llama_index.core.agent import FunctionAgent
from llama_index.core.agent.workflow import AgentInput, AgentOutput, ToolCall, ToolCallResult
from llama_index.core.callbacks import CallbackManager, TokenCountingHandler
from llama_index.llms.openai_like import OpenAILike
from llama_index.tools.mcp import BasicMCPClient, McpToolSpec


GITHUB_HEADERS = {"Authorization": f"Bearer {os.getenv('GITHUB_PERSONAL_ACCESS_TOKEN', '')}"}

PROMPT_DIRECT = (
    "Using the available GitHub and Context7 MCP tools, do BOTH tasks: "
    "1) GitHub (owner='PrefectHQ', repo='fastmcp'): get the latest release, list the latest 3 commits, "
    "and list the top 3 open pull requests. "
    "2) Context7: resolve the library ID for 'fastmcp' (query: 'FastMCP custom_route') and query its docs for 'custom_route'. "
    "Return a concise combined report with exact release tag, commit SHAs, PR titles, and a 2-sentence summary of custom_route."
)

PROMPT_CONDUCTOR = (
    "Using execute_plan with return_mode='all', do BOTH tasks: "
    "1) GitHub (owner='PrefectHQ', repo='fastmcp'): get the latest release, list the latest 3 commits, "
    "and list the top 3 open pull requests. "
    "2) Context7: resolve the library ID for 'fastmcp' (query: 'FastMCP custom_route') and query its docs for 'custom_route'. "
    "Return a concise combined report with exact release tag, commit SHAs, PR titles, and a 2-sentence summary of custom_route."
)


async def run_case(label: str, clients: list[BasicMCPClient], prompt: str, token_counter: TokenCountingHandler) -> dict:
    mcp_tools = []
    for client in clients:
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
        handler = agent.run(prompt, max_iterations=20)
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
        context_window=32768,
        temperature=0.0,
    )

    direct = await run_case(
        "35 tools (GH+C7 direct)",
        [
            BasicMCPClient("https://mcp.context7.com/mcp"),
            BasicMCPClient("https://api.githubcopilot.com/mcp/", headers=GITHUB_HEADERS),
        ],
        PROMPT_DIRECT,
        token_counter,
    )
    conductor = await run_case(
        "1 tool   (MCP Conductor)",
        [BasicMCPClient("http://127.0.0.1:8050/mcp")],
        PROMPT_CONDUCTOR,
        token_counter,
    )

    print("\n" + "=" * 105)
    print("REAL CLOUD MCP BENCHMARK — Official GitHub (33 tools) + Context7 (2 tools) = 35 Tools (qwen3.5-4b)")
    print("=" * 105)
    for r in (direct, conductor):
        llm_pct = (r["llm_total_s"] / r["elapsed_s"] * 100) if r["elapsed_s"] else 0.0
        print(
            f"- {r['label']:<25} ({r['tools_exposed']:2d} exposed): {r['elapsed_s']:6.2f}s "
            f"(LLM={r['llm_total_s']:.2f}s [{llm_pct:.1f}%] steps={r['llm_steps_s']}, "
            f"MCP={r['tool_total_ms']:.0f}ms) | "
            f"{r['tool_calls']:2d} calls ({r['tool_errors']} errs) | "
            f"{r['total_tokens']:5d} tok (in={r['prompt_tokens']}, out={r['completion_tokens']}) | {r['status']}"
        )

    print("\n--- Conductor response (first 800 chars) ---\n" + conductor["response"][:800])


if __name__ == "__main__":
    asyncio.run(main())
