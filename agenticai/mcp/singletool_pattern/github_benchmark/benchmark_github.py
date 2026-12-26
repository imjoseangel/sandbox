import asyncio
import json
import time
from pathlib import Path

from llama_index.core import Settings
from llama_index.core.agent import FunctionAgent
from llama_index.core.agent.workflow import AgentInput, AgentOutput, ToolCall, ToolCallResult
from llama_index.core.callbacks import CallbackManager, TokenCountingHandler
from llama_index.llms.openai_like import OpenAILike
from llama_index.tools.mcp import BasicMCPClient, McpToolSpec

TRACE_FILE = Path("github_benchmark/traces.jsonl")

PROMPT = (
    "Perform a complete health audit of the public GitHub repository PrefectHQ/fastmcp. "
    "Gather ALL of the following using the available tools: "
    "1) Repository metadata (stars, forks, open issues, license), "
    "2) Programming languages, "
    "3) Latest release, "
    "4) Top 3 contributors, "
    "5) Most recent 3 commits, "
    "6) Top 3 open issues, and "
    "7) Top 3 open pull requests. "
    "Present a concise structured audit report with exact numbers."
)


def log_span(name: str, start_ns: int, end_ns: int, attrs: dict) -> None:
    entry = {
        "span": name,
        "duration_ms": round((end_ns - start_ns) / 1e6, 3),
        "attributes": attrs,
    }
    with TRACE_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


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

    llm_phase_ms: list[float] = []
    tool_phase_ms: list[float] = []
    phase_start_ns = time.perf_counter_ns()
    tool_start_ns: dict[str, int] = {}

    run_t0 = time.perf_counter_ns()
    try:
        handler = agent.run(PROMPT, max_iterations=25)
        async for ev in handler.stream_events():
            now_ns = time.perf_counter_ns()
            if isinstance(ev, AgentInput):
                phase_start_ns = now_ns
            elif isinstance(ev, AgentOutput):
                llm_steps += 1
                llm_phase_ms.append((now_ns - phase_start_ns) / 1e6)
                log_span("agent.llm_step", phase_start_ns, now_ns, {"case": label, "step": llm_steps})
            elif isinstance(ev, ToolCall):
                tool_calls += 1
                tool_start_ns[ev.tool_id] = now_ns
            elif isinstance(ev, ToolCallResult):
                t_start = tool_start_ns.pop(ev.tool_id, now_ns)
                tool_phase_ms.append((now_ns - t_start) / 1e6)
                log_span("agent.tool_call", t_start, now_ns, {"case": label, "tool": ev.tool_name})
                out_text = str(ev.tool_output)
                if (
                    getattr(ev.tool_output, "is_error", False)
                    or '"status": "validation_failed"' in out_text
                    or '"status": "failed"' in out_text
                    or "validation error" in out_text.lower()
                ):
                    tool_errors += 1
        response = await handler
        response_text = str(response)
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
        "llm_total_s": sum(llm_phase_ms) / 1000.0,
        "llm_steps_s": [round(x / 1000.0, 2) for x in llm_phase_ms],
        "tool_calls": tool_calls,
        "tool_total_ms": sum(tool_phase_ms),
        "tool_errors": tool_errors,
        "prompt_tokens": token_counter.prompt_llm_token_count,
        "completion_tokens": token_counter.completion_llm_token_count,
        "total_tokens": token_counter.total_llm_token_count,
        "response": response_text,
    }


async def main():
    TRACE_FILE.write_text("", encoding="utf-8")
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

    direct = await run_case("10 tools (GitHub direct)", "http://127.0.0.1:8041/mcp", token_counter)
    proxy = await run_case("1 tool   (proxy -> 10)", "http://127.0.0.1:8042/mcp", token_counter)

    print("\n" + "=" * 100)
    print("GITHUB MCP BENCHMARK — PrefectHQ/fastmcp 7-Endpoint Audit (qwen3.5-4b, FunctionAgent)")
    print("=" * 100)
    for r in (direct, proxy):
        llm_pct = (r["llm_total_s"] / r["elapsed_s"] * 100) if r["elapsed_s"] else 0.0
        print(
            f"- {r['label']:<24}: {r['elapsed_s']:6.2f}s "
            f"(LLM={r['llm_total_s']:.2f}s [{llm_pct:.1f}%] steps={r['llm_steps_s']}, "
            f"MCP/GitHub={r['tool_total_ms']:.0f}ms) | "
            f"{r['tool_calls']:2d} calls ({r['tool_errors']} errs) | "
            f"{r['total_tokens']:5d} tok (in={r['prompt_tokens']}, out={r['completion_tokens']}) | {r['status']}"
        )

    print("\n--- Direct response (first 600 chars) ---\n" + direct["response"][:600])
    print("\n--- Proxy response (first 600 chars) ---\n" + proxy["response"][:600])


if __name__ == "__main__":
    asyncio.run(main())
