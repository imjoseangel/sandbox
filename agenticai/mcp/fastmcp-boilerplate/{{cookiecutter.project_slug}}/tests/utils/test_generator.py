import json

import pytest

from app.utils.exceptions import GenUsersException
from app.utils.generator import UserGenerator


def test_generator():
    # GIVEN
    generator = UserGenerator(quantity=10)

    # WHEN
    users = generator.generate()

    # THEN
    assert isinstance(users, list)
    assert len(users) == 10


def test_writer(tmp_path):
    # GIVEN
    data = tmp_path / "data"
    data.mkdir()
    file_path = data / "user.json"
    generator = UserGenerator(quantity=1, data_file=file_path)

    # WHEN
    generator.writer(generator.generate())

    # THEN
    with open(file=file_path, mode="r", encoding="utf-8") as fp:
        users = json.load(fp)
    assert isinstance(users, list)
    assert len(users) == 1


def test_limit_quantity():
    # GIVEN
    quantity = 1001

    # WHEN
    with pytest.raises(GenUsersException) as error:
        UserGenerator(quantity=quantity)

    # THEN
    assert (
        str(error.value) == "The quantity 1001 is too large, the limit is 1000"
    )
