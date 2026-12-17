from decimal import Decimal
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

PositiveCapacityMW = Annotated[
    Decimal, Field(gt=0, allow_inf_nan=False, max_digits=18, decimal_places=6)
]


class GridDataInput(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )


class PowerSourceInput(GridDataInput):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    total_capacity_mw: PositiveCapacityMW = Field(alias="capacity")


class PowerRequirementInput(GridDataInput):
    source_id: str = Field(alias="sourceId", min_length=1)
    required_capacity_mw: PositiveCapacityMW = Field(alias="capacity")


class PowerConsumerInput(GridDataInput):
    name: str = Field(min_length=1)
    priority: int = Field(ge=1, strict=True)
    required_power: list[PowerRequirementInput] = Field(alias="requiredPower", min_length=1)

    @model_validator(mode="after")
    def validate_unique_requirements(self) -> Self:
        if len({item.source_id for item in self.required_power}) != len(self.required_power):
            raise ValueError("Duplicate source ID in requiredPower")
        return self


class PowerSourcesInput(GridDataInput):
    sources: list[PowerSourceInput]

    @model_validator(mode="after")
    def validate_unique_source_ids(self) -> Self:
        if len({source.id for source in self.sources}) != len(self.sources):
            raise ValueError("Duplicate source ID in sources")
        return self


class PowerConsumersInput(GridDataInput):
    consumers: list[PowerConsumerInput]
