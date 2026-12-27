from pydantic import BaseModel, Field


class LivenessCheck(BaseModel):
    status: str = Field(
        default="OK", description="Returns the liveness state of the API."
    )


class ReadinessCheck(BaseModel):
    status: str = Field(
        default="OK", description="Returns the readiness state of the API."
    )


class UserSummary(BaseModel):
    first_name: str
    last_name: str
    country_code: str
    age: int
    gender: str


class UserSearchResult(BaseModel):
    users: list[UserSummary] = Field(
        description="Matching user records up to the requested quantity."
    )
    count: int = Field(description="Number of users returned in this page.")
    total_matches: int = Field(
        description="Total number of matching users in the dataset."
    )
    has_more: bool = Field(
        description=(
            "True when more matching users exist than returned; increase "
            "quantity to retrieve additional records."
        )
    )
