"""Logs are structured JSON lines carrying the Source and run id."""

import json
import logging

from nyc_registry.logs import JsonFormatter


def format_record(**extra: object) -> dict[str, object]:
    logger = logging.getLogger("test")
    record = logger.makeRecord("test", logging.ERROR, __file__, 1, "boom %s", ("x",), None)
    record.__dict__.update(extra)
    entry: dict[str, object] = json.loads(JsonFormatter().format(record))
    return entry


def test_a_record_becomes_one_json_object_with_its_extra_fields() -> None:
    entry = format_record(source="nta_2020", run_id="r-1")
    assert entry["message"] == "boom x"
    assert entry["level"] == "ERROR"
    assert (entry["source"], entry["run_id"]) == ("nta_2020", "r-1")


def test_an_exception_is_included() -> None:
    logger = logging.getLogger("test")
    try:
        raise ValueError("bad")
    except ValueError:
        import sys

        record = logger.makeRecord("t", logging.ERROR, __file__, 1, "m", (), sys.exc_info())
    entry = json.loads(JsonFormatter().format(record))
    assert "ValueError: bad" in entry["exception"]
