from decimal import Decimal

from pydantic import BaseModel, ConfigDict


class SourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    total_capacity_mw: Decimal
    available_capacity_mw: Decimal
