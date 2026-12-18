from pydantic_settings import BaseSettings, SettingsConfigDict

from power_grid_management.services.capacity_allocation import AllocationStrategyName


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )
    database_url: str
    allocation_strategy: AllocationStrategyName = "partial"
