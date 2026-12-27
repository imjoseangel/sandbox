from enum import StrEnum

from pydantic import BaseModel


class UserGender(StrEnum):
    FEMALE = "female"
    MALE = "male"


class User(BaseModel):
    first_name: str
    last_name: str
    address: str
    country_code: str
    dob: str
    age: int
    gender: str
