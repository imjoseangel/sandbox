import json
from typing import List, Optional
from fastmcp import FastMCP
from faker import Faker


mcp = FastMCP("Synthetic-User-Factory-MultiTool")


@mcp.tool()
def validate_locales(locales: List[str]) -> str:
    """
    Check whether each requested Faker locale code is supported.
    Example: locales=["es_ES", "ja_JP", "fr_FR"]
    """
    validation_results = []
    for locale in locales:
        try:
            Faker(locale)
            validation_results.append({"locale": locale, "valid": True})
        except Exception as e:
            validation_results.append({"locale": locale, "valid": False, "error": str(e)})

    return json.dumps(
        {
            "results": validation_results,
            "all_valid": all(r["valid"] for r in validation_results),
        },
        indent=2,
        ensure_ascii=False,
    )


@mcp.tool()
def count_users(locale: str, count: int) -> str:
    """
    Return the count metadata for a single locale batch.
    Call once per locale when summing multiple locales.
    """
    return json.dumps(
        {"locale": locale, "count": count},
        indent=2,
        ensure_ascii=False,
    )


@mcp.tool()
def preview_user(
    locale: str,
    include_address: bool = False,
    include_company: bool = False,
    seed: Optional[int] = None,
) -> str:
    """
    Generate 1 sample synthetic user for a single locale to preview its structure.
    """
    try:
        fake = Faker(locale)
        if seed is not None:
            Faker.seed(seed)

        user = {
            "name": fake.name(),
            "email": fake.email(),
            "country": fake.current_country(),
        }
        if include_address:
            user["address"] = fake.address().replace("\n", ", ")
            user["phone"] = fake.phone_number()
        if include_company:
            user["company"] = fake.company()
            user["job"] = fake.job()

        return json.dumps({"locale": locale, "sample": user}, indent=2, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"locale": locale, "error": str(e)}, indent=2, ensure_ascii=False)


@mcp.tool()
def generate_users(
    locale: str,
    count: int,
    include_address: bool = False,
    include_company: bool = False,
    seed: Optional[int] = None,
) -> str:
    """
    Generate synthetic user records for a single locale.
    """
    try:
        fake = Faker(locale)
        if seed is not None:
            Faker.seed(seed)
    except Exception as e:
        return json.dumps(
            {"locale": locale, "error": f"Invalid Locale: {str(e)}"},
            indent=2,
            ensure_ascii=False,
        )

    users = []
    for _ in range(count):
        user = {
            "name": fake.name(),
            "email": fake.email(),
            "country": fake.current_country(),
        }
        if include_address:
            user["address"] = fake.address().replace("\n", ", ")
            user["phone"] = fake.phone_number()
        if include_company:
            user["company"] = fake.company()
            user["job"] = fake.job()
        users.append(user)

    return json.dumps(
        {"locale": locale, "total_generated": len(users), "data": users},
        indent=2,
        ensure_ascii=False,
    )


if __name__ == "__main__":
    mcp.run(transport="http", host="127.0.0.1", port=8001)
