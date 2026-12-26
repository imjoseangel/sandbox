from app.models import PlanStep
from app.utils.compressor import compact_json
from app.utils.planner import (
    build_execution_waves,
    preflight_validate,
    resolve_refs,
)
from app.utils.registry import RegisteredTool


def _tool(name: str, upstream: str, required: list[str], props: list[str], parallel_safe: bool):
    return RegisteredTool(
        qualified_name=name,
        upstream_name=upstream,
        raw_name=name.split(".")[-1],
        schema={
            "required": required,
            "properties": {p: {"type": "string"} for p in props},
        },
        description="",
        signature=f"- {name}()",
        parallel_safe=parallel_safe,
        cache_ttl_seconds=0,
    )


def test_auto_dag_waves_mixed_upstreams():
    tools = {
        "github.get_repo": _tool("github.get_repo", "github", ["owner", "repo"], ["owner", "repo"], True),
        "github.get_languages": _tool("github.get_languages", "github", ["owner", "repo"], ["owner", "repo"], True),
        "cohort.validate_locales": _tool("cohort.validate_locales", "cohort", ["locales"], ["locales"], False),
        "cohort.add_users": _tool("cohort.add_users", "cohort", ["locale", "count"], ["locale", "count"], False),
    }
    steps = [
        PlanStep(tool="github.get_repo", args={"owner": "a", "repo": "b"}),
        PlanStep(tool="github.get_languages", args={"owner": "a", "repo": "b"}),
        PlanStep(tool="cohort.validate_locales", args={"locales": ["ja_JP"]}),
        PlanStep(tool="cohort.add_users", args={"locale": "ja_JP", "count": 5}),
    ]
    waves = build_execution_waves(steps, tools)
    # Wave 0: both github reads + first cohort step run concurrently
    # Wave 1: second stateful cohort step runs strictly after Wave 0
    assert len(waves) == 2
    assert [idx for idx, _ in waves[0]] == [0, 1, 2]
    assert [idx for idx, _ in waves[1]] == [3]


def test_preflight_filters_defaults_per_tool():
    tools = {
        "github.get_repo": _tool("github.get_repo", "github", ["owner", "repo"], ["owner", "repo"], True),
        "github.list_commits": _tool("github.list_commits", "github", ["owner", "repo"], ["owner", "repo", "limit"], True),
    }
    steps = [
        PlanStep(tool="github.get_repo", args={}),
        PlanStep(tool="github.list_commits", args={}),
    ]
    errors = preflight_validate(
        steps, tools, defaults={"owner": "PrefectHQ", "repo": "fastmcp", "limit": 3}
    )
    assert errors == []


def test_resolve_refs_and_compact_json():
    store = {"r": {"count": 10, "name": "fastmcp"}}
    resolved = resolve_refs({"n": "{{r.count}}", "label": "repo={{r.name}}"}, store)
    assert resolved == {"n": 10, "label": "repo=fastmcp"}
    assert compact_json({"a": 1, "b": None, "c": "", "d": []}) == '{"a":1}'
