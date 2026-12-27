import json
from functools import lru_cache
from pathlib import Path

USERS_FILE = Path(__file__).parent / "data" / "users.json"


@lru_cache(maxsize=1)
def _load_users() -> tuple[dict, ...]:
    with open(file=USERS_FILE, encoding="utf-8") as fp:
        return tuple(json.load(fp))


class RandomUserClient:
    def __init__(
        self,
        quantity: int,
        country_code: str | None = None,
        age: int | None = None,
        gender: str | None = None,
    ):
        self.quantity = quantity
        self.country_code = country_code.upper() if country_code else None
        self.age = age
        self.gender = gender.lower() if gender else None
        self.users = _load_users()

    def fetch_users_by_country(self) -> tuple[list[dict], int]:
        return self._get_data(param="country_code")

    def fetch_users_by_age(self) -> tuple[list[dict], int]:
        return self._get_data(param="age")

    def fetch_users_by_gender(self) -> tuple[list[dict], int]:
        return self._get_data(param="gender")

    def _get_data(self, param: str) -> tuple[list[dict], int]:
        target = getattr(self, param)
        matches = [
            user
            for user in self.users
            if (
                user[param] == target
                if isinstance(user[param], str)
                else user[param] > target
            )
        ]
        return matches[: self.quantity], len(matches)
