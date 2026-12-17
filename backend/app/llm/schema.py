"""Turn a Pydantic model into a JSON schema that Groq accepts in strict mode:
every property listed in `required`, `additionalProperties: false` on every object, optional
values expressed as a union with null, and references inlined."""

from __future__ import annotations

import copy
import hashlib
import json
from typing import Any

from pydantic import BaseModel

_DROP = {"title", "default", "examples", "description_markdown"}


def _inline(node: Any, defs: dict[str, Any]) -> Any:
    if isinstance(node, dict):
        if "$ref" in node:
            name = node["$ref"].split("/")[-1]
            merged = {**copy.deepcopy(defs[name]), **{k: v for k, v in node.items() if k != "$ref"}}
            return _inline(merged, defs)
        return {k: _inline(v, defs) for k, v in node.items() if k not in _DROP and k != "$defs"}
    if isinstance(node, list):
        return [_inline(v, defs) for v in node]
    return node


def _strict(node: Any) -> Any:
    if isinstance(node, dict):
        node = {k: _strict(v) for k, v in node.items()}
        if "const" in node:  # strict mode documents enum, not const
            node["enum"] = [node.pop("const")]
        if node.get("type") == "object" or "properties" in node:
            props = node.get("properties", {})
            node["type"] = "object"
            node["properties"] = props
            node["required"] = list(props)
            node["additionalProperties"] = False
        # Pydantic writes Optional[X] as anyOf [X, null]; flatten simple cases to a type list.
        any_of = node.get("anyOf")
        if isinstance(any_of, list) and len(any_of) == 2 and {"type": "null"} in any_of:
            other = next(o for o in any_of if o != {"type": "null"})
            if set(other) <= {"type", "enum", "description"} and isinstance(other.get("type"), str):
                rest = {k: v for k, v in node.items() if k != "anyOf"}
                flat = {**rest, **other, "type": [other["type"], "null"]}
                if "enum" in flat:
                    flat["enum"] = [*flat["enum"], None]
                return flat
        return node
    if isinstance(node, list):
        return [_strict(v) for v in node]
    return node


def strict_schema(model: type[BaseModel]) -> dict[str, Any]:
    raw = model.model_json_schema()
    defs = raw.get("$defs", {})
    schema: dict[str, Any] = _strict(_inline(raw, defs))
    return schema


def schema_version(model: type[BaseModel]) -> str:
    """Changes automatically whenever the output model changes."""
    encoded = json.dumps(strict_schema(model), sort_keys=True).encode()
    return hashlib.sha256(encoded).hexdigest()[:12]
