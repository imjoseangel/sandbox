import json
import random
from typing import Dict, List
from fastmcp import FastMCP
from faker import Faker

mcp = FastMCP("Complex-Cohort-MultiTool")

_USERS: List[dict] = []


def _assign_field(field: str, dist: Dict[str, int], seed: int, cast_int: bool = False) -> str:
    if sum(dist.values()) != len(_USERS):
        return json.dumps(
            {"error": f"{field} total ({sum(dist.values())}) != current_total ({len(_USERS)})"}
        )
    rng = random.Random(seed)
    values = [int(k) if cast_int else k for k, n in dist.items() for _ in range(n)]
    rng.shuffle(values)
    for u, v in zip(_USERS, values):
        u[field] = v
    return json.dumps({"field": field, "updated_users": len(_USERS), "distribution": dist}, indent=2)


@mcp.tool()
def validate_locales(locales: List[str]) -> str:
    """Step 1: Validate Faker locale codes and reset the working cohort."""
    _USERS.clear()
    results = []
    for loc in locales:
        try:
            Faker(loc)
            results.append({"locale": loc, "valid": True})
        except Exception as e:
            results.append({"locale": loc, "valid": False, "error": str(e)})
    return json.dumps({"all_valid": all(r["valid"] for r in results), "results": results}, indent=2)


@mcp.tool()
def add_users_for_locale(locale: str, count: int, seed: int = 1337) -> str:
    """Step 2: Generate `count` users for ONE locale and append to the working cohort. Call once per locale."""
    Faker.seed(seed)
    fake = Faker(locale)
    for _ in range(count):
        _USERS.append(
            {
                "name": fake.name(),
                "email": fake.email(),
                "locale": locale,
                "country": fake.current_country(),
                "job": fake.job(),
            }
        )
    return json.dumps({"locale": locale, "added": count, "current_total": len(_USERS)}, indent=2)


@mcp.tool()
def assign_genders(gender_counts: Dict[str, int], seed: int = 1337) -> str:
    """Step 3: Assign gender distribution (e.g. {"female": 55, "male": 55, "non_binary": 10}). Call AFTER adding all users."""
    return _assign_field("gender", gender_counts, seed)


@mcp.tool()
def assign_eye_colors(eye_color_counts: Dict[str, int], seed: int = 1337) -> str:
    """Step 4: Assign eye_color distribution (e.g. {"blue": 40, "brown": 50, "green": 20, "hazel": 10}). Call AFTER adding all users."""
    return _assign_field("eye_color", eye_color_counts, seed)


@mcp.tool()
def assign_hair_colors(hair_color_counts: Dict[str, int], seed: int = 1337) -> str:
    """Step 5: Assign hair_color distribution (e.g. {"black": 45, "brown": 35, "blonde": 25, "red": 15}). Call AFTER adding all users."""
    return _assign_field("hair_color", hair_color_counts, seed)


@mcp.tool()
def assign_heights(height_cm_counts: Dict[str, int], seed: int = 1337) -> str:
    """Step 6: Assign height_cm distribution (e.g. {"192": 15, "178": 40, "165": 45, "148": 20}). Call AFTER adding all users."""
    return _assign_field("height_cm", height_cm_counts, seed, cast_int=True)


@mcp.tool()
def assign_age_brackets(age_bracket_counts: Dict[str, int], seed: int = 1337) -> str:
    """Step 7: Assign age_bracket and exact age (e.g. {"18-25": 30, "26-40": 45, "41-60": 30, "61-80": 15}). Call AFTER adding all users."""
    if sum(age_bracket_counts.values()) != len(_USERS):
        return json.dumps(
            {
                "error": f"age_bracket_counts total ({sum(age_bracket_counts.values())}) != current_total ({len(_USERS)})"
            }
        )
    rng = random.Random(seed)
    brackets = [k for k, n in age_bracket_counts.items() for _ in range(n)]
    rng.shuffle(brackets)
    for u, br in zip(_USERS, brackets):
        lo, hi = (int(x) for x in br.split("-"))
        u["age_bracket"] = br
        u["age"] = rng.randint(lo, hi)
    return json.dumps(
        {"field": "age_bracket", "updated_users": len(_USERS), "distribution": age_bracket_counts},
        indent=2,
    )


@mcp.tool()
def get_cohort_summary() -> str:
    """Step 8: Return final cohort counts and 5 sample users after all attributes are assigned."""
    def _tally(key: str) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for u in _USERS:
            val = str(u.get(key, "MISSING"))
            counts[val] = counts.get(val, 0) + 1
        return counts

    return json.dumps(
        {
            "status": "ok",
            "total_generated": len(_USERS),
            "locales": _tally("locale"),
            "gender_counts": _tally("gender"),
            "eye_color_counts": _tally("eye_color"),
            "hair_color_counts": _tally("hair_color"),
            "height_cm_counts": _tally("height_cm"),
            "age_bracket_counts": _tally("age_bracket"),
            "samples": _USERS[:5],
        },
        indent=2,
        ensure_ascii=False,
    )


if __name__ == "__main__":
    mcp.run(transport="http", host="127.0.0.1", port=8031)
