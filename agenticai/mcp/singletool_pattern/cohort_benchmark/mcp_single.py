import json
import random
from typing import Dict
from fastmcp import FastMCP
from faker import Faker

mcp = FastMCP("User-Cohort-SingleTool")


@mcp.tool()
def build_user_cohort(
    locales: Dict[str, int],
    eye_color: str,
    gender_counts: Dict[str, int],
    height_cm_counts: Dict[str, int],
    seed: int = 42,
) -> str:
    """
    Validate locales, verify totals, and generate a complete synthetic user cohort
    with eye color, gender, and height distributions in ONE deterministic call.

    Example arguments:
    - locales: {"ja_JP": 10, "es_ES": 5, "en_US": 35}
    - eye_color: "blue"
    - gender_counts: {"female": 10, "male": 40}
    - height_cm_counts: {"190": 10, "163": 30, "140": 10}
    - seed: 42
    """
    # 1. Validate locales
    for loc in locales:
        try:
            Faker(loc)
        except Exception as e:
            return json.dumps({"error": f"Invalid locale '{loc}': {e}"})

    total = sum(locales.values())
    if sum(gender_counts.values()) != total:
        return json.dumps(
            {
                "error": f"gender_counts total ({sum(gender_counts.values())}) != locales total ({total})"
            }
        )
    if sum(height_cm_counts.values()) != total:
        return json.dumps(
            {
                "error": f"height_cm_counts total ({sum(height_cm_counts.values())}) != locales total ({total})"
            }
        )

    # 2. Generate base users per locale
    Faker.seed(seed)
    rng = random.Random(seed)
    users = []
    for loc, count in locales.items():
        fake = Faker(loc)
        for _ in range(count):
            users.append(
                {
                    "name": fake.name(),
                    "email": fake.email(),
                    "locale": loc,
                    "eye_color": eye_color,
                }
            )

    # 3. Assign gender and height distributions deterministically
    genders = [g for g, n in gender_counts.items() for _ in range(n)]
    heights = [int(h) for h, n in height_cm_counts.items() for _ in range(n)]
    rng.shuffle(genders)
    rng.shuffle(heights)

    for user, g, h in zip(users, genders, heights):
        user["gender"] = g
        user["height_cm"] = h

    return json.dumps(
        {
            "status": "ok",
            "total_generated": len(users),
            "locales": locales,
            "eye_color": eye_color,
            "gender_counts": gender_counts,
            "height_cm_counts": height_cm_counts,
            "samples": users[:3],
        },
        indent=2,
        ensure_ascii=False,
    )


if __name__ == "__main__":
    mcp.run(transport="http", host="127.0.0.1", port=8010)
