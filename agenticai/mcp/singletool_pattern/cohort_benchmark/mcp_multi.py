import json
import random
from typing import Dict, List
from fastmcp import FastMCP
from faker import Faker

mcp = FastMCP("User-Cohort-MultiTool")

# In-memory dataset store shared across the 5 sequential tool calls
_USERS: List[dict] = []


@mcp.tool()
def validate_locales(locales: List[str]) -> str:
    """
    Step 1: Validate a list of Faker locale codes and reset the working dataset.
    Example: locales=["ja_JP", "es_ES", "en_US"]
    """
    _USERS.clear()
    results = []
    for loc in locales:
        try:
            Faker(loc)
            results.append({"locale": loc, "valid": True})
        except Exception as e:
            results.append({"locale": loc, "valid": False, "error": str(e)})
    return json.dumps(
        {"all_valid": all(r["valid"] for r in results), "results": results},
        indent=2,
        ensure_ascii=False,
    )


@mcp.tool()
def add_users_for_locale(locale: str, count: int, seed: int = 42) -> str:
    """
    Step 2: Generate `count` users for a SINGLE locale and append them to the working dataset.
    Call this tool once per locale.
    """
    Faker.seed(seed)
    fake = Faker(locale)
    for _ in range(count):
        _USERS.append(
            {
                "name": fake.name(),
                "email": fake.email(),
                "locale": locale,
            }
        )
    return json.dumps(
        {"locale": locale, "added": count, "current_total": len(_USERS)},
        indent=2,
        ensure_ascii=False,
    )


@mcp.tool()
def set_eye_color(eye_color: str) -> str:
    """
    Step 3: Assign `eye_color` (e.g. "blue") to all users currently in the working dataset.
    Must be called AFTER all users have been added.
    """
    for u in _USERS:
        u["eye_color"] = eye_color
    return json.dumps(
        {"eye_color": eye_color, "updated_users": len(_USERS)},
        indent=2,
        ensure_ascii=False,
    )


@mcp.tool()
def set_genders(female_count: int, male_count: int, seed: int = 42) -> str:
    """
    Step 4: Assign gender distribution across the working dataset.
    Must be called AFTER all users have been added.
    """
    if female_count + male_count != len(_USERS):
        return json.dumps(
            {
                "error": f"female_count + male_count ({female_count + male_count}) != current_total ({len(_USERS)})"
            }
        )
    genders = ["female"] * female_count + ["male"] * male_count
    random.Random(seed).shuffle(genders)
    for u, g in zip(_USERS, genders):
        u["gender"] = g
    return json.dumps(
        {"gender_counts": {"female": female_count, "male": male_count}, "updated_users": len(_USERS)},
        indent=2,
        ensure_ascii=False,
    )


@mcp.tool()
def set_heights_and_summarize(height_cm_counts: Dict[str, int], seed: int = 42) -> str:
    """
    Step 5: Assign height_cm distribution across the working dataset and return the final summary.
    Example: height_cm_counts={"190": 10, "163": 30, "140": 10}
    Must be called AFTER all users have been added.
    """
    if sum(height_cm_counts.values()) != len(_USERS):
        return json.dumps(
            {
                "error": f"height_cm_counts total ({sum(height_cm_counts.values())}) != current_total ({len(_USERS)})"
            }
        )
    heights = [int(h) for h, n in height_cm_counts.items() for _ in range(n)]
    random.Random(seed).shuffle(heights)
    for u, h in zip(_USERS, heights):
        u["height_cm"] = h

    locale_counts: Dict[str, int] = {}
    for u in _USERS:
        locale_counts[u["locale"]] = locale_counts.get(u["locale"], 0) + 1

    return json.dumps(
        {
            "status": "ok",
            "total_generated": len(_USERS),
            "locales": locale_counts,
            "height_cm_counts": height_cm_counts,
            "samples": _USERS[:3],
        },
        indent=2,
        ensure_ascii=False,
    )


if __name__ == "__main__":
    mcp.run(transport="http", host="127.0.0.1", port=8011)
