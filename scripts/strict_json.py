"""Read a JSON file as RFC 8259 defines it, for the files this repository publishes as data.

    read_json(path)  the parsed value; OSError when the file cannot be read, InvalidJSON (a ValueError)
                     when it is not UTF-8 or not strict JSON

Python's json module accepts text that other readers refuse or read differently. This reader refuses:
- a key repeated in an object, at any depth: json keeps the last value, other readers may keep the first;
- NaN, Infinity and -Infinity, which are not JSON;
- a \\u escape of half a surrogate pair, which no UTF-8 output can hold.

Which fields a document needs, and their values, is checked by its own reader. Standard library only:
scripts/publish_release.py runs without installed packages.
"""

from __future__ import annotations

import json
from pathlib import Path


class InvalidJSON(ValueError):
    """The file is not strict JSON; the message says why, without the file name."""


def read_json(path: Path) -> object:
    try:
        value = json.loads(path.read_bytes().decode("utf-8"), object_pairs_hook=_object, parse_constant=_constant)
        json.dumps(value, ensure_ascii=False).encode("utf-8")
    except UnicodeDecodeError as exc:
        raise InvalidJSON(f"not valid UTF-8: {exc.reason} at byte {exc.start}") from None
    except UnicodeEncodeError:
        raise InvalidJSON("a string has an unpaired surrogate") from None
    except RecursionError:
        raise InvalidJSON("nested too deeply") from None
    except InvalidJSON:
        raise
    except ValueError as exc:  # JSONDecodeError, or an integer with more digits than Python converts
        raise InvalidJSON(f"invalid JSON: {exc}") from None
    return value


def _object(pairs: list[tuple[str, object]]) -> dict:
    result: dict = {}
    for key, value in pairs:
        if key in result:
            raise InvalidJSON(f"duplicate key {key}")
        result[key] = value
    return result


def _constant(name: str) -> object:
    raise InvalidJSON(f"{name} is not a JSON value")
