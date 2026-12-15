import argparse
from pathlib import Path

from power_grid_management.config import Settings
from power_grid_management.database import make_engine, make_session_factory
from power_grid_management.schemas.import_grid_data import PowerConsumersInput, PowerSourcesInput
from power_grid_management.services.import_grid_data import import_grid_data


def main() -> None:
    parser = argparse.ArgumentParser(description="Import power grid data")

    parser.add_argument(
        "--sources",
        type=Path,
        default=Path("data/sources.json"),
    )
    parser.add_argument(
        "--consumers",
        type=Path,
        default=Path("data/consumers.json"),
    )

    args = parser.parse_args()

    sources = PowerSourcesInput.model_validate_json(args.sources.read_text(encoding="utf-8"))

    consumers = PowerConsumersInput.model_validate_json(args.consumers.read_text(encoding="utf-8"))

    engine = make_engine(Settings().database_url)
    session_factory = make_session_factory(engine)

    try:
        with session_factory.begin() as session:
            import_grid_data(session, sources, consumers)
    finally:
        engine.dispose()

    print("Power grid imported successfully")


if __name__ == "__main__":
    main()
