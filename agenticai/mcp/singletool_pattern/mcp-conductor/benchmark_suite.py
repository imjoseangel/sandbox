import asyncio
import json
import os
import time
import httpx
from fastmcp import Client as FastMCPClient
from llama_index.core import Settings
from llama_index.core.agent import FunctionAgent
from llama_index.core.agent.workflow import AgentInput, AgentOutput, ToolCall, ToolCallResult
from llama_index.core.callbacks import CallbackManager, TokenCountingHandler
from llama_index.llms.openai_like import OpenAILike
from llama_index.tools.mcp import BasicMCPClient, McpToolSpec

GITHUB_HEADERS = {"Authorization": f"Bearer {os.getenv('GITHUB_PERSONAL_ACCESS_TOKEN', '')}"}


async def run_agent(
    label: str,
    clients: list[BasicMCPClient],
    prompt: str,
    token_counter: TokenCountingHandler,
    max_iterations: int = 15,
) -> dict:
    mcp_tools = []
    for c in clients:
        mcp_tools.extend(await McpToolSpec(client=c).to_tool_list_async())

    agent = FunctionAgent(tools=mcp_tools, verbose=False)
    token_counter.reset_counts()
    llm_steps = 0
    tool_calls = 0
    tool_errors = 0
    status = "ok"
    llm_ms: list[float] = []
    tool_ms: list[float] = []
    phase_t0 = time.perf_counter_ns()
    tool_t0: dict[str, int] = {}
    run_t0 = time.perf_counter_ns()
    response_text = ""

    try:
        handler = agent.run(prompt, max_iterations=max_iterations)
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

    return {
        "label": label,
        "tools_exposed": len(mcp_tools),
        "status": status,
        "elapsed_s": (time.perf_counter_ns() - run_t0) / 1e9,
        "llm_steps": llm_steps,
        "llm_s": sum(llm_ms) / 1000.0,
        "mcp_ms": sum(tool_ms),
        "calls": tool_calls,
        "errs": tool_errors,
        "tok_in": token_counter.prompt_llm_token_count,
        "tok_out": token_counter.completion_llm_token_count,
        "tok_tot": token_counter.total_llm_token_count,
        "response": response_text,
    }


def fmt(r: dict) -> str:
    return (
        f"{r['label']:<30} | tools={r['tools_exposed']:3d} | {r['elapsed_s']:6.2f}s "
        f"| MCP={r['mcp_ms']:6.0f}ms | steps={r['llm_steps']:2d} | calls={r['calls']:2d}({r['errs']}e) "
        f"| tok={r['tok_tot']:6d} (in={r['tok_in']},out={r['tok_out']}) | {r['status']}"
    )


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

    rows = []

    # ------------------------------------------------------------------
    # SCENARIO 1: 106-Tool Mega-Catalog (5 MCPs: Playwright + ChromeDT + GH + C7 + Cohort)
    # ------------------------------------------------------------------
    p1_direct = (
        "Get the latest release tag of PrefectHQ/fastmcp from GitHub and "
        "resolve the library ID for 'fastmcp' on Context7. Be concise."
    )
    p1_cond = (
        "Use discover_tools to find the GitHub latest release tool and Context7 resolve-library-id tool, "
        "then execute both in ONE execute_plan call (return_mode='all') for PrefectHQ/fastmcp. Be concise."
    )
    s1_direct = await run_agent(
        "S1: 106 tools (5 MCPs direct)",
        [
            BasicMCPClient("npx", args=["-y", "@playwright/mcp@latest"]),
            BasicMCPClient("npx", args=["-y", "chrome-devtools-mcp@latest"]),
            BasicMCPClient("https://mcp.context7.com/mcp"),
            BasicMCPClient("https://api.githubcopilot.com/mcp/", headers=GITHUB_HEADERS),
            BasicMCPClient("http://127.0.0.1:8031/mcp"),
        ],
        p1_direct,
        token_counter,
    )
    s1_cond = await run_agent(
        "S1: 2 tools (Conductor 106)",
        [BasicMCPClient("http://127.0.0.1:8051/mcp")],
        p1_cond,
        token_counter,
    )
    rows.extend([s1_direct, s1_cond])

    # ------------------------------------------------------------------
    # SCENARIO 2: Multi-Hop Data Chaining (save_as + {{alias.field}})
    # ------------------------------------------------------------------
    p2_direct = (
        "For GitHub repo PrefectHQ/fastmcp: 1) get the latest release, "
        "2) using that release's target_commitish SHA, fetch that exact commit with get_commit, "
        "3) return the release tag_name, commit SHA, and commit author name."
    )
    p2_cond = (
        "In ONE execute_plan call (return_mode='all'), for GitHub repo PrefectHQ/fastmcp: "
        "step 1: call github.get_latest_release with save_as='rel'; "
        "step 2: call github.get_commit with sha='{{rel.target_commitish}}'. "
        "Return the release tag_name, commit SHA, and commit author name."
    )
    s2_direct = await run_agent(
        "S2: Multi-Hop Direct (33 GH)",
        [BasicMCPClient("https://api.githubcopilot.com/mcp/", headers=GITHUB_HEADERS)],
        p2_direct,
        token_counter,
    )
    s2_cond = await run_agent(
        "S2: Multi-Hop Conductor ({{ref}})",
        [BasicMCPClient("http://127.0.0.1:8050/mcp")],
        p2_cond,
        token_counter,
    )
    rows.extend([s2_direct, s2_cond])

    # ------------------------------------------------------------------
    # SCENARIO 3: TTL Cache Speedup (Cold vs Warm repeat execute_plan)
    # ------------------------------------------------------------------
    plan_payload = {
        "steps": [
            {"tool": "github.get_latest_release", "args": {"owner": "PrefectHQ", "repo": "fastmcp"}},
            {"tool": "github.list_commits", "args": {"owner": "PrefectHQ", "repo": "fastmcp", "perPage": 3}},
        ],
        "return_mode": "all",
    }
    async with FastMCPClient("http://127.0.0.1:8050/mcp") as c:
        t0 = time.perf_counter_ns()
        r_cold = await c.call_tool("execute_plan", plan_payload)
        cold_ms = (time.perf_counter_ns() - t0) / 1e6

        t1 = time.perf_counter_ns()
        r_warm = await c.call_tool("execute_plan", plan_payload)
        warm_ms = (time.perf_counter_ns() - t1) / 1e6

        # --------------------------------------------------------------
        # SCENARIO 4: Concurrent Load (5 simultaneous execute_plan calls)
        # --------------------------------------------------------------
        t2 = time.perf_counter_ns()
        conc_results = await asyncio.gather(
            *[c.call_tool("execute_plan", plan_payload) for _ in range(5)]
        )
        conc_ms = (time.perf_counter_ns() - t2) / 1e6
        conc_ok = sum(1 for r in conc_results if not r.is_error)

        # --------------------------------------------------------------
        # SCENARIO 5: Partial Failure + partial_data Recovery
        # --------------------------------------------------------------
        t3 = time.perf_counter_ns()
        r_partial = await c.call_tool(
            "execute_plan",
            {
                "steps": [
                    {"tool": "github.get_latest_release", "args": {"owner": "PrefectHQ", "repo": "fastmcp"}},
                    {"tool": "github.get_latest_release", "args": {"owner": "PrefectHQ", "repo": "does-not-exist-99999"}},
                ],
                "return_mode": "all",
            },
        )
        partial_ms = (time.perf_counter_ns() - t3) / 1e6
        partial_text = "".join(getattr(b, "text", "") for b in (r_partial.content or []))

    # Read Prometheus cache hits
    metrics_text = httpx.get("http://127.0.0.1:8050/metrics", timeout=5.0).text
    cache_lines = [l for l in metrics_text.splitlines() if l.startswith("mcp_conductor_cache_hits_total")]

    print("\n" + "=" * 115)
    print("ENTERPRISE BENCHMARK SUITE — MCP CONDUCTOR (qwen3.5-4b, 32K ctx)")
    print("=" * 115)
    for r in rows:
        print(fmt(r))

    print("\n--- S2 Conductor Response (verify {{rel.target_commitish}} chaining) ---")
    print(s2_cond["response"][:500])

    print("\n--- S3 TTL Cache Speedup (Cold vs Warm, 2 live GitHub calls) ---")
    print(f"Cold call: {cold_ms:.1f} ms | Warm cached call: {warm_ms:.1f} ms | Speedup: {cold_ms / max(warm_ms, 0.1):.1f}x")
    print("Prometheus cache hits:", cache_lines)

    print("\n--- S4 Concurrent Load (5 parallel execute_plan calls) ---")
    print(f"5 concurrent plans: {conc_ok}/5 ok in {conc_ms:.1f} ms total ({conc_ms/5:.1f} ms avg)")

    print("\n--- S5 Partial Failure & partial_data Recovery ---")
    print(f"Elapsed: {partial_ms:.1f} ms | has partial_data: {'partial_data' in partial_text} | has v4.2.10: {'v4.2.10' in partial_text}")
    print("Snippet:", partial_text[:350])


if __name__ == "__main__":
    asyncio.run(main())
