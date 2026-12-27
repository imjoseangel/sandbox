import json
from datetime import UTC, datetime
from pathlib import Path

from faker import Faker

from app.utils import COUNTRIES, USERS_DATA_FILE
from app.utils.exceptions import GenUsersException
from app.utils.models import User, UserGender


class UserGenerator:
    def __init__(self, quantity: int, data_file: Path | None = None) -> None:
        if quantity > 1000:
            raise GenUsersException(
                f"The quantity {quantity} is too large, the limit is 1000"
            )
        self.quantity = quantity
        self.data_file = data_file or USERS_DATA_FILE

    def generate(self) -> list[dict[str, str]]:
        fake = Faker()
        users: list[dict[str, str]] = []
        for _ in range(self.quantity):
            user_dob = fake.date_of_birth(minimum_age=10, maximum_age=100)
            user_gender = fake.random_element(
                list(UserGender.__members__.values())
            ).value
            user = User(
                first_name=(
                    fake.first_name_male()
                    if user_gender == UserGender.MALE
                    else fake.first_name_female()
                ),
                last_name=fake.last_name(),
                address=f"{fake.street_address()}, {fake.city()}",
                country_code=fake.random_element(COUNTRIES),
                dob=user_dob.isoformat(),
                age=int((datetime.now(tz=UTC).date() - user_dob).days / 365),
                gender=user_gender,
            )
            users.append(user.model_dump())
        return users

    def writer(self, users: list[dict[str, str]]) -> None:
        with open(file=self.data_file, mode="w", encoding="utf-8") as fp:
            json.dump(users, fp)


if __name__ == "__main__":
    generator = UserGenerator(quantity=1000)
    generator.writer(generator.generate())
