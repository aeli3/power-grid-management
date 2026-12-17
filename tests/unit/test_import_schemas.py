import json
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import BaseModel, ValidationError

from power_grid_management.schemas.import_grid_data import (
    PowerConsumerInput,
    PowerConsumersInput,
    PowerRequirementInput,
    PowerSourceInput,
    PowerSourcesInput,
)
from power_grid_management.services.import_grid_data import validate_source_references

DATA_DIR = Path(__file__).resolve().parents[2] / "data"


# Fixtures


@pytest.fixture
def valid_source() -> dict[str, object]:
    return {
        "id": "1",
        "name": "Solar Farm",
        "capacity": 150.25,
    }


@pytest.fixture
def valid_consumer() -> dict[str, object]:
    return {
        "name": "Hospital Complex",
        "priority": 1,
        "requiredPower": [
            {"sourceId": "1", "capacity": 50},
            {"sourceId": "2", "capacity": 100},
        ],
    }


@pytest.fixture
def valid_requirement() -> dict[str, object]:
    return {
        "sourceId": "1",
        "capacity": 50,
    }


# Helpers


def assert_validation_error(
    model: type[BaseModel],
    data: object,
    error_type: str,
    location: tuple[str | int, ...],
    match: str | None = None,
) -> None:
    with pytest.raises(ValidationError, match=match) as exc_info:
        model.model_validate(data)

    (error,) = exc_info.value.errors()

    assert error["type"] == error_type
    assert error["loc"] == location


# Positive tests


def test_parse_power_sources(valid_source: dict[str, object]) -> None:
    data = json.dumps({"sources": [valid_source]})

    parsed = PowerSourcesInput.model_validate_json(data)

    assert len(parsed.sources) == 1

    source = parsed.sources[0]

    assert source.id == "1"
    assert source.name == "Solar Farm"
    assert isinstance(source.total_capacity_mw, Decimal)
    assert source.total_capacity_mw == Decimal("150.25")


def test_parse_consumers(valid_consumer: dict[str, object]) -> None:
    data = json.dumps({"consumers": [valid_consumer]})

    parsed = PowerConsumersInput.model_validate_json(data)

    assert len(parsed.consumers) == 1

    consumer = parsed.consumers[0]

    assert consumer.name == "Hospital Complex"
    assert consumer.priority == 1
    assert len(consumer.required_power) == 2

    requirement = consumer.required_power[0]

    assert requirement.source_id == "1"
    assert isinstance(requirement.required_capacity_mw, Decimal)
    assert requirement.required_capacity_mw == Decimal("50")


def test_accept_numeric_string_capacity(
    valid_source: dict[str, object],
) -> None:
    valid_source["capacity"] = "150.25"

    source = PowerSourceInput.model_validate(valid_source)

    assert source.total_capacity_mw == Decimal("150.25")


def test_strip_surrounding_whitespace(
    valid_source: dict[str, object],
) -> None:
    valid_source["name"] = "  Solar Farm  "

    source = PowerSourceInput.model_validate(valid_source)

    assert source.name == "Solar Farm"


# Capacity validation


@pytest.mark.parametrize("capacity", [0, -1, -100])
def test_reject_invalid_source_capacity(
    valid_source: dict[str, object],
    capacity: int,
) -> None:
    valid_source["capacity"] = capacity

    assert_validation_error(
        PowerSourceInput,
        valid_source,
        "greater_than",
        ("capacity",),
    )


@pytest.mark.parametrize("capacity", [0, -1, -100])
def test_reject_invalid_required_capacity(
    valid_requirement: dict[str, object],
    capacity: int,
) -> None:
    valid_requirement["capacity"] = capacity

    assert_validation_error(
        PowerRequirementInput,
        valid_requirement,
        "greater_than",
        ("capacity",),
    )


def test_reject_non_numeric_source_capacity(
    valid_source: dict[str, object],
) -> None:
    valid_source["capacity"] = "abc"

    assert_validation_error(
        PowerSourceInput,
        valid_source,
        "decimal_parsing",
        ("capacity",),
    )


def test_reject_non_numeric_required_capacity(
    valid_requirement: dict[str, object],
) -> None:
    valid_requirement["capacity"] = "abc"

    assert_validation_error(
        PowerRequirementInput,
        valid_requirement,
        "decimal_parsing",
        ("capacity",),
    )


# Priority validation


@pytest.mark.parametrize("priority", [0, -1])
def test_reject_invalid_priority_levels(
    valid_consumer: dict[str, object],
    priority: int,
) -> None:
    valid_consumer["priority"] = priority

    assert_validation_error(
        PowerConsumerInput,
        valid_consumer,
        "greater_than_equal",
        ("priority",),
    )


@pytest.mark.parametrize("priority", ["1", "abc", 1.5, True])
def test_reject_invalid_priority_types(
    valid_consumer: dict[str, object],
    priority: object,
) -> None:
    valid_consumer["priority"] = priority

    assert_validation_error(
        PowerConsumerInput,
        valid_consumer,
        "int_type",
        ("priority",),
    )


# Name validation


@pytest.mark.parametrize("name", ["", " ", "   ", "\t\n"])
def test_reject_empty_consumer_name(
    valid_consumer: dict[str, object],
    name: str,
) -> None:
    valid_consumer["name"] = name

    assert_validation_error(
        PowerConsumerInput,
        valid_consumer,
        "string_too_short",
        ("name",),
    )


@pytest.mark.parametrize("name", ["", " ", "   ", "\t\n"])
def test_reject_empty_source_name(
    valid_source: dict[str, object],
    name: str,
) -> None:
    valid_source["name"] = name

    assert_validation_error(
        PowerSourceInput,
        valid_source,
        "string_too_short",
        ("name",),
    )


@pytest.mark.parametrize("source_id", ["", "   ", "\t\n"])
def test_reject_blank_source_ids(
    valid_source: dict[str, object],
    valid_requirement: dict[str, object],
    source_id: str,
) -> None:
    valid_source["id"] = source_id
    valid_requirement["sourceId"] = source_id

    assert_validation_error(PowerSourceInput, valid_source, "string_too_short", ("id",))
    assert_validation_error(
        PowerRequirementInput, valid_requirement, "string_too_short", ("sourceId",)
    )


# Missing required fields


@pytest.mark.parametrize("field", ["id", "name", "capacity"])
def test_reject_missing_source_fields(
    valid_source: dict[str, object],
    field: str,
) -> None:
    del valid_source[field]

    assert_validation_error(
        PowerSourceInput,
        valid_source,
        "missing",
        (field,),
    )


@pytest.mark.parametrize("field", ["name", "priority", "requiredPower"])
def test_reject_missing_consumer_fields(
    valid_consumer: dict[str, object],
    field: str,
) -> None:
    del valid_consumer[field]

    assert_validation_error(
        PowerConsumerInput,
        valid_consumer,
        "missing",
        (field,),
    )


@pytest.mark.parametrize("field", ["sourceId", "capacity"])
def test_reject_missing_requirement_fields(
    valid_requirement: dict[str, object],
    field: str,
) -> None:
    del valid_requirement[field]

    assert_validation_error(
        PowerRequirementInput,
        valid_requirement,
        "missing",
        (field,),
    )


# Unknown fields


def test_reject_unknown_source_field(
    valid_source: dict[str, object],
) -> None:
    valid_source["unknownField"] = "unexpected"

    assert_validation_error(
        PowerSourceInput,
        valid_source,
        "extra_forbidden",
        ("unknownField",),
    )


def test_reject_unknown_consumer_field(
    valid_consumer: dict[str, object],
) -> None:
    valid_consumer["unknownField"] = "unexpected"

    assert_validation_error(
        PowerConsumerInput,
        valid_consumer,
        "extra_forbidden",
        ("unknownField",),
    )


def test_reject_unknown_requirement_field(
    valid_requirement: dict[str, object],
) -> None:
    valid_requirement["unknownField"] = "unexpected"

    assert_validation_error(
        PowerRequirementInput,
        valid_requirement,
        "extra_forbidden",
        ("unknownField",),
    )


def test_reject_misspelled_capacity_field(
    valid_source: dict[str, object],
) -> None:
    valid_source["capcity"] = valid_source.pop("capacity")

    with pytest.raises(ValidationError) as exc_info:
        PowerSourceInput.model_validate(valid_source)

    errors = {(error["type"], error["loc"]) for error in exc_info.value.errors()}

    assert errors == {
        ("missing", ("capacity",)),
        ("extra_forbidden", ("capcity",)),
    }


# Business rule validation


def test_reject_consumers_with_no_required_power(
    valid_consumer: dict[str, object],
) -> None:
    valid_consumer["requiredPower"] = []

    assert_validation_error(
        PowerConsumerInput,
        valid_consumer,
        "too_short",
        ("requiredPower",),
    )


def test_reject_duplicate_source_ids(
    valid_source: dict[str, object],
) -> None:
    data = {
        "sources": [
            valid_source,
            {**valid_source, "name": "Wind Farm"},
        ]
    }

    assert_validation_error(
        PowerSourcesInput,
        data,
        "value_error",
        (),
        match="(?i)duplicate",
    )


def test_reject_duplicate_source_requirements_within_consumer(
    valid_consumer: dict[str, object],
) -> None:
    valid_consumer["requiredPower"] = [
        {"sourceId": "1", "capacity": 50},
        {"sourceId": "1", "capacity": 100},
    ]

    assert_validation_error(
        PowerConsumerInput,
        valid_consumer,
        "value_error",
        (),
        match="(?i)duplicate",
    )


def test_accept_consumers_with_equal_priority(
    valid_consumer: dict[str, object],
) -> None:
    data = {
        "consumers": [
            valid_consumer,
            {**valid_consumer, "name": "Train Station"},
        ]
    }

    parsed = PowerConsumersInput.model_validate(data)

    assert len(parsed.consumers) == 2
    assert parsed.consumers[0].priority == parsed.consumers[1].priority


# Application data smoke tests


def test_current_sources_file_is_valid() -> None:
    """Validation raises an exception if the input file is invalid."""
    PowerSourcesInput.model_validate_json((DATA_DIR / "sources.json").read_text(encoding="utf-8"))


def test_current_consumers_file_is_valid() -> None:
    """Validation raises an exception if the input file is invalid."""
    PowerConsumersInput.model_validate_json(
        (DATA_DIR / "consumers.json").read_text(encoding="utf-8")
    )


def test_current_data_source_references_are_valid() -> None:
    sources = PowerSourcesInput.model_validate_json(
        (DATA_DIR / "sources.json").read_text(encoding="utf-8")
    )
    consumers = PowerConsumersInput.model_validate_json(
        (DATA_DIR / "consumers.json").read_text(encoding="utf-8")
    )

    validate_source_references(sources, consumers)
