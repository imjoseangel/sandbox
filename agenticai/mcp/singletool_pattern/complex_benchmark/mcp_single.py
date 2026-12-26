import json
import random
from typing import Dict
from fastmcp import FastMCP
from faker import Faker

mcp = FastMCP("Complex-Cohort-SingleTool")


def _sample_age(bracket: str, rng: random.Random) -> int:
    lo, hi = (int(x) for x in bracket.split("-"))
    return rng.randint(lo, hi)


@mcp.tool()
def build_complex_cohort(
    locales: Dict[str, int],
    gender_counts: Dict[str, int],
    eye_color_counts: Dict[str, int],
    hair_color_counts: Dict[str, int],
    height_cm_counts: Dict[str, int],
    age_bracket_counts: Dict[str, int],
    seed: int = 1337,
) -> str:
    """
    Validate all locales, verify all distribution totals match, and generate a complete
    multi-attribute synthetic user cohort in ONE deterministic call.

    Example arguments:
    - locales: {"ja_JP": 15, "es_ES": 20, "de_DE": 25, "fr_FR": 15, "pt_BR": 25, "it_IT": 20}
    - gender_counts: {"female": 55, "male": 55, "non_binary": 10}
    - eye_color_counts: {"blue": 40, "brown": 50, "green": 20, "hazel": 10}
    - hair_color_counts: {"black": 45, "brown": 35, "blonde": 25, "red": 15}
    - height_cm_counts: {"192": 15, "178": 40, "165": 45, "148": 20}
    - age_bracket_counts: {"18-25": 30, "26-40": 45, "41-60": 30, "61-80": 15}
    - seed: 1337
    """
    for loc in locales:
        try:
            Faker(loc)
        except Exception as e:
            return json.dumps({"error": f"Invalid locale '{loc}': {e}"})

    total = sum(locales.values())
    for name, dist in [
        ("gender_counts", gender_counts),
        ("eye_color_counts", eye_color_counts),
        ("hair_color_counts", hair_color_counts),
        ("height_cm_counts", height_cm_counts),
        ("age_bracket_counts", age_bracket_counts),
    ]:
        if sum(dist.values()) != total:
            return json.dumps({"error": f"{name} total ({sum(dist.values())}) != locales total ({total})"})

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
                    "country": fake.current_country(),
                    "job": fake.job(),
                }
            )

    def _expand(dist: Dict[str, int]) -> list:
        items = [k for k, n in dist.items() for _ in range(n)]
        rng.shuffle(items)
        return items

    genders = _expand(gender_counts)
    eyes = _expand(eye_color_counts)
    hairs = _expand(hair_color_counts)
    heights = [int(h) for h in _expand(height_cm_counts)]
    brackets = _expand(age_bracket_counts)

    for u, g, e, hr, ht, br in zip(users, genders, eyes, hairs, heights, brackets):
        u["gender"] = g
        u["eye_color"] = e
        u["hair_color"] = hr
        u["height_cm"] = ht
        u["age_bracket"] = br
        u["age"] = _sample_age(br, rng)

    return json.dumps(
        {
            "status": "ok",
            "total_generated": len(users),
            "locales": locales,
            "gender_counts": gender_counts,
            "eye_color_counts": eye_color_counts,
            "hair_color_counts": hair_color_counts,
            "height_cm_counts": height_cm_counts,
            "age_bracket_counts": age_bracket_counts,
            "samples": users[:5],
        },
        indent=2,
        ensure_ascii=False,
    )


if __name__ == "__main__":
    mcp.run(transport="http", host="127.0.0.1", port=8020)
