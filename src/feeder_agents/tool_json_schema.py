"""Portable tool JSON values without recursive-schema erasure.

Runtime validation remains Pydantic JsonValue. The finite schema below exposes
the allowed JSON categories to tool adapters that cannot expand recursive refs.
Nested JSON is validated locally before any executable action is applied.
"""
from typing import Annotated

from pydantic import JsonValue, WithJsonSchema

ToolJsonValue = Annotated[JsonValue, WithJsonSchema({
    'anyOf': [
        {'type': 'null'}, {'type': 'boolean'}, {'type': 'integer'},
        {'type': 'number'}, {'type': 'string'},
        {'type': 'array', 'items': {}},
        {'type': 'object', 'additionalProperties': True},
    ]
})]
