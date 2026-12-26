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
from opentelemetry import trace

tracer = trace.get_tracer("benchmark_3way")
TRACE_FILE = Path("complex_benchmark/traces.jsonl")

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


def log_span(name: str, start_ns: int, end_ns: int, attrs: dict) -> None:
    entry = {
        "span": name,
        "start_ms": round(start_ns / 1e6, 3),
        "duration_ms": round((end_ns - start_ns) / 1e6, 3),
        "attributes": attrs,
    }
    with TRACE_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


async def run_case(label: str, mcp_url: str, token_counter: TokenCountingHandler) -> dict:
    conn_t0 = time.perf_counter_ns()
    client = BasicMCPClient(command_or_url=mcp_url)
    tool_spec = McpToolSpec(client=client)
    mcp_tools = await tool_spec.to_tool_list_async()
    conn_ms = (time.perf_counter_ns() - conn_t0) / 1e6
    log_span("agent.mcp_connect", conn_t0, time.perf_counter_ns(), {"case": label, "tools": len(mcp_tools)})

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
    proxy_exec_ms: float | None = None
    used_for_each = False

    run_t0 = time.perf_counter_ns()
    with tracer.start_as_current_span(f"benchmark.{label}"):
        try:
            handler = agent.run(PROMPT, max_iterations=30)
            async for ev in handler.stream_events():
                now_ns = time.perf_counter_ns()
                if isinstance(ev, AgentInput):
                    phase_start_ns = now_ns
                elif isinstance(ev, AgentOutput):
                    llm_steps += 1
                    dt_ms = (now_ns - phase_start_ns) / 1e6
                    llm_phase_ms.append(dt_ms)
                    log_span("agent.llm_step", phase_start_ns, now_ns, {"case": label, "step": llm_steps})
                elif isinstance(ev, ToolCall):
                    tool_calls += 1
                    tool_start_ns[ev.tool_id] = now_ns
                    if "for_each" in str(ev.tool_kwargs):
                        used_for_each = True
                elif isinstance(ev, ToolCallResult):
                    t_start = tool_start_ns.pop(ev.tool_id, now_ns)
                    dt_ms = (now_ns - t_start) / 1e6
                    tool_phase_ms.append(dt_ms)
                    log_span(
                        "agent.tool_call",
                        t_start,
                        now_ns,
                        {"case": label, "tool": ev.tool_name},
                    )
                    out_text = str(ev.tool_output)
                    if "proxy_exec_ms" in out_text:
                        try:
                            # Extract proxy_exec_ms from JSON inside ToolOutput
                            idx = out_text.find('"proxy_exec_ms"')
                            if idx != -1:
                                snippet = out_text[idx:].split(",")[0].split(":")[1].strip().rstrip("}")
                                proxy_exec_ms = float(snippet)
                        except Exception:
                            pass
                    if (
                        getattr(ev.tool_output, "is_error", False)
                        or '"error":' in out_text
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

    run_t1 = time.perf_counter_ns()
    elapsed_s = (run_t1 - run_t0) / 1e9
    log_span("agent.run_total", run_t0, run_t1, {"case": label, "status": status})

    return {
        "label": label,
        "tools_exposed": len(mcp_tools),
        "status": status,
        "elapsed_s": elapsed_s,
        "conn_ms": conn_ms,
        "llm_steps": llm_steps,
        "llm_total_s": sum(llm_phase_ms) / 1000.0,
        "llm_steps_s": [round(x / 1000.0, 2) for x in llm_phase_ms],
        "tool_calls": tool_calls,
        "tool_total_ms": sum(tool_phase_ms),
        "proxy_exec_ms": proxy_exec_ms,
        "used_for_each": used_for_each,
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

    multi = await run_case("8 tools (direct)", "http://127.0.0.1:8031/mcp", token_counter)
    proxy = await run_case("1 tool  (best proxy)", "http://127.0.0.1:8032/mcp", token_counter)
    single = await run_case("1 tool  (native)", "http://127.0.0.1:8020/mcp", token_counter)

    print("\n" + "=" * 100)
    print("3-WAY COMPARISON + BOTTLENECK WATERFALL (qwen3.5-4b, FunctionAgent)")
    print("=" * 100)
    for r in (multi, proxy, single):
        llm_pct = (r["llm_total_s"] / r["elapsed_s"] * 100) if r["elapsed_s"] else 0.0
        extra = f" | proxy_exec={r['proxy_exec_ms']}ms | for_each={r['used_for_each']}" if r["proxy_exec_ms"] is not None else ""
        print(
            f"- {r['label']:<20}: {r['elapsed_s']:6.2f}s "
            f"(LLM={r['llm_total_s']:.2f}s [{llm_pct:.1f}%] steps={r['llm_steps_s']}, "
            f"MCP/tools={r['tool_total_ms']:.0f}ms{extra}) | "
            f"{r['tool_calls']:2d} calls ({r['tool_errors']} errs) | "
            f"{r['total_tokens']:5d} tok (in={r['prompt_tokens']}, out={r['completion_tokens']}) | {r['status']}"
        )

    print(f"\nOTel-compatible trace written to: {TRACE_FILE}")


if __name__ == "__main__":
    asyncio.run(main())
