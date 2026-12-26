import asyncio
import time
from llama_index.core import Settings
from llama_index.core.agent import FunctionAgent
from llama_index.core.agent.workflow import AgentOutput, ToolCall, ToolCallResult
from llama_index.core.callbacks import CallbackManager, TokenCountingHandler
from llama_index.llms.openai_like import OpenAILike
from llama_index.tools.mcp import BasicMCPClient, McpToolSpec


def setup_llm(token_counter: TokenCountingHandler):
    """
    Configure LM Studio (OpenAI-compatible local server)
    """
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


async def run_example(
    agent: FunctionAgent,
    token_counter: TokenCountingHandler,
    example_name: str,
    prompt: str,
    max_iterations: int = 30,
):
    """Helper function to run an example and collect benchmark metrics."""
    print(f"\n{'='*80}")
    print(f"🧪 EXAMPLE: {example_name}")
    print(f"{'='*80}")
    print(f"📝 Prompt: {prompt}\n")

    token_counter.reset_counts()
    llm_steps = 0
    tool_calls = 0
    tool_errors = 0
    status = "ok"
    start = time.perf_counter()

    try:
        handler = agent.run(prompt, max_iterations=max_iterations)
        async for ev in handler.stream_events():
            if isinstance(ev, AgentOutput):
                llm_steps += 1
            elif isinstance(ev, ToolCall):
                tool_calls += 1
            elif isinstance(ev, ToolCallResult):
                out_text = str(ev.tool_output)
                if (
                    getattr(ev.tool_output, "is_error", False)
                    or "validation error" in out_text.lower()
                    or "isError=True" in out_text
                ):
                    tool_errors += 1
        response = await handler
        print(f"\n✅ Response:\n{response}\n")
    except Exception as e:
        status = f"error: {type(e).__name__}"
        print(f"\n❌ Failed: {e}\n")

    elapsed_s = time.perf_counter() - start
    metrics = {
        "example": example_name,
        "status": status,
        "elapsed_s": round(elapsed_s, 2),
        "llm_steps": llm_steps,
        "tool_calls": tool_calls,
        "tool_errors": tool_errors,
        "prompt_tokens": token_counter.prompt_llm_token_count,
        "completion_tokens": token_counter.completion_llm_token_count,
        "total_tokens": token_counter.total_llm_token_count,
    }
    print(f"📊 Metrics: {metrics}")
    return metrics


def print_summary(results: list[dict]):
    print(f"\n{'='*80}")
    print("📊 BENCHMARK SUMMARY (multitool_pattern)")
    print(f"{'='*80}")
    header = f"{'Example':<30} {'Status':<10} {'Time(s)':>7} {'Steps':>5} {'Calls':>5} {'Errs':>4} {'TokIn':>7} {'TokOut':>7} {'TokTot':>7}"
    print(header)
    print("-" * len(header))
    for r in results:
        print(
            f"{r['example']:<30} {r['status'][:10]:<10} {r['elapsed_s']:>7.2f} "
            f"{r['llm_steps']:>5} {r['tool_calls']:>5} {r['tool_errors']:>4} "
            f"{r['prompt_tokens']:>7} {r['completion_tokens']:>7} {r['total_tokens']:>7}"
        )
    print("-" * len(header))
    print(
        f"{'TOTAL':<30} {'':<10} {sum(r['elapsed_s'] for r in results):>7.2f} "
        f"{sum(r['llm_steps'] for r in results):>5} {sum(r['tool_calls'] for r in results):>5} "
        f"{sum(r['tool_errors'] for r in results):>4} "
        f"{sum(r['prompt_tokens'] for r in results):>7} {sum(r['completion_tokens'] for r in results):>7} "
        f"{sum(r['total_tokens'] for r in results):>7}"
    )


async def main():
    token_counter = TokenCountingHandler()
    setup_llm(token_counter)
    client = BasicMCPClient(command_or_url="http://127.0.0.1:8001/mcp")

    print("🔌 Connecting to Synthetic User Factory (Multi-Tool)...")
    try:
        tool_spec = McpToolSpec(client=client)
        mcp_tools = await tool_spec.to_tool_list_async()
        print(f"✅ Connected! Available tools: {len(mcp_tools)}")
    except Exception as e:
        print(f"❌ Connection failed: {e}")
        return

    agent = FunctionAgent(tools=mcp_tools, verbose=True)
    results = []

    # Example 1: Validate locales before generation
    results.append(await run_example(
        agent,
        token_counter,
        "Validate Locales",
        "Before generating data, please VALIDATE if these locales are supported: "
        "es_ES (Spain), ja_JP (Japan), and fr_FR (France).",
    ))

    # Example 2: Preview samples from multiple locales
    results.append(await run_example(
        agent,
        token_counter,
        "Preview Samples",
        "Show me a PREVIEW of what user data looks like for: "
        "1. Italy (it_IT) with address and company details "
        "2. Germany (de_DE) with just basic info. "
        "Just one sample per locale.",
    ))

    # Example 3: Count total users
    results.append(await run_example(
        agent,
        token_counter,
        "Count Total Users",
        "Tell me how many total users would be generated if I request: "
        "5 users from Brazil (pt_BR), 10 from India (en_IN), and 3 from Mexico (es_MX).",
    ))

    # Example 4: Full generation with multiple locales
    results.append(await run_example(
        agent,
        token_counter,
        "Generate Multi-Locale Dataset",
        "GENERATE a dataset with: "
        "3 users from Spain (es_ES) with addresses and phones, "
        "2 users from Japan (ja_JP) with names, emails, and company details, "
        "1 user from France (fr_FR) with complete information. "
        "Use seed 42.",
    ))

    # Example 5: Complex multi-step workflow
    results.append(await run_example(
        agent,
        token_counter,
        "Multi-Step Workflow",
        "Execute these operations: validate, count, and generate for locales en_US, zh_CN, and ar_SA. "
        "Generate 10 users from each locale with addresses included.",
        max_iterations=25,
    ))

    print_summary(results)


if __name__ == "__main__":
    asyncio.run(main())
