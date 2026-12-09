"""Safe deterministic workflow condition evaluator & data mapper (ZERO eval/exec)."""

from __future__ import annotations

import re
from typing import Any

from app.core.exceptions import ValidationDomainError

_ALLOWED_LEAF_OPS = frozenset({"equals", "not_equals", "gt", "lt", "contains", "exists"})
_ALLOWED_LOGIC_OPS = frozenset({"and", "or", "not"})
_SAFE_PATH_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*(\.[a-zA-Z0-9_]+){0,6}$")
_TEMPLATE_REF_RE = re.compile(r"^\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*(?:\.[a-zA-Z0-9_]+){0,6})\s*\}\}$")


def resolve_context_path(context: dict[str, Any], path: str) -> tuple[bool, Any]:
    """Safely traverse nested dicts using a validated dotted path (no attribute/dunder access)."""
    if not _SAFE_PATH_RE.match(path):
        raise ValidationDomainError(f"Invalid context field path '{path}'.")
    parts = path.split(".")
    cur: Any = context
    for part in parts:
        if part.startswith("_"):
            raise ValidationDomainError("Private/dunder paths are prohibited in workflow expressions.")
        if isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return False, None
    return True, cur


def validate_condition_node(node: Any, *, depth: int = 0) -> None:
    """Validate structured condition AST strictly before workflow publication."""
    if depth > 6:
        raise ValidationDomainError("Condition nesting depth exceeds maximum allowed (6).")
    if not isinstance(node, dict):
        raise ValidationDomainError("Condition expression must be a structured JSON object.")
    op = node.get("op")
    if not isinstance(op, str):
        raise ValidationDomainError("Condition node must declare string operator 'op'.")
    op_low = op.strip().lower()

    if op_low in _ALLOWED_LOGIC_OPS:
        if op_low == "not":
            if "operand" not in node:
                raise ValidationDomainError("'not' condition requires 'operand'.")
            validate_condition_node(node["operand"], depth=depth + 1)
            return
        children = node.get("conditions")
        if not isinstance(children, list) or not children or len(children) > 12:
            raise ValidationDomainError(
                f"Logical operator '{op_low}' requires a non-empty list of 1..12 'conditions'."
            )
        for child in children:
            validate_condition_node(child, depth=depth + 1)
        return

    if op_low in _ALLOWED_LEAF_OPS:
        field = node.get("field")
        if not isinstance(field, str) or not _SAFE_PATH_RE.match(field):
            raise ValidationDomainError(
                f"Condition operator '{op_low}' requires a valid dotted 'field' path."
            )
        if op_low != "exists" and "value" not in node:
            raise ValidationDomainError(f"Condition operator '{op_low}' requires a 'value'.")
        return

    raise ValidationDomainError(
        f"Unsupported condition operator '{op}'. Allowed: "
        f"{sorted(_ALLOWED_LEAF_OPS | _ALLOWED_LOGIC_OPS)}."
    )


def evaluate_condition(node: dict[str, Any], context: dict[str, Any]) -> bool:
    """Deterministically evaluate a validated structured condition AST (zero eval/exec)."""
    validate_condition_node(node)
    op = str(node["op"]).strip().lower()

    if op == "and":
        return all(evaluate_condition(child, context) for child in node["conditions"])
    if op == "or":
        return any(evaluate_condition(child, context) for child in node["conditions"])
    if op == "not":
        return not evaluate_condition(node["operand"], context)

    found, actual = resolve_context_path(context, str(node["field"]))
    if op == "exists":
        return found and actual is not None

    expected = node.get("value")
    if op == "equals":
        return bool(found and actual == expected)
    if op == "not_equals":
        return bool((not found) or actual != expected)
    if op == "gt":
        if not found or isinstance(actual, bool) or isinstance(expected, bool):
            return False
        if isinstance(actual, (int, float)) and isinstance(expected, (int, float)):
            return bool(actual > expected)
        return False
    if op == "lt":
        if not found or isinstance(actual, bool) or isinstance(expected, bool):
            return False
        if isinstance(actual, (int, float)) and isinstance(expected, (int, float)):
            return bool(actual < expected)
        return False
    if op == "contains":
        if not found or actual is None:
            return False
        if isinstance(actual, str):
            return str(expected) in actual
        if isinstance(actual, list):
            return expected in actual
        return False
    return False


def apply_safe_data_mapping(mapping: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    """Safely map literal values or `{{context.path}}` references into a flat/nested dict."""
    if not isinstance(mapping, dict) or len(mapping) > 50:
        raise ValidationDomainError("data_map_transform requires a dict mapping of <= 50 keys.")
    out: dict[str, Any] = {}
    for key, val in mapping.items():
        if isinstance(val, str):
            match = _TEMPLATE_REF_RE.match(val.strip())
            if match:
                _, resolved = resolve_context_path(context, match.group(1))
                out[str(key)] = resolved
            else:
                out[str(key)] = val
        elif isinstance(val, (int, float, bool)) or val is None:
            out[str(key)] = val
        elif isinstance(val, dict):
            out[str(key)] = apply_safe_data_mapping(val, context)
        elif isinstance(val, list):
            mapped_list: list[Any] = []
            for item in val[:100]:
                if isinstance(item, dict):
                    mapped_list.append(apply_safe_data_mapping(item, context))
                elif isinstance(item, str):
                    m = _TEMPLATE_REF_RE.match(item.strip())
                    if m:
                        _, resolved_item = resolve_context_path(context, m.group(1))
                        mapped_list.append(resolved_item)
                    else:
                        mapped_list.append(item)
                elif isinstance(item, (int, float, bool)) or item is None:
                    mapped_list.append(item)
                else:
                    mapped_list.append(str(item))
            out[str(key)] = mapped_list
        else:
            out[str(key)] = str(val)
    return out
