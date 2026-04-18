"""jsonschema-based argument validation — Chapter 6.

Tool arguments emitted by the model are validated against the tool's
`input_schema` before dispatch. A failure returns a structured error
the model reads on its next turn; the tool function never runs with
malformed input.
"""

from __future__ import annotations

from dataclasses import dataclass

from jsonschema import Draft202012Validator


@dataclass(frozen=True)
class ValidationError:
    message: str
    path: str  # JSON-pointer-ish; e.g. "args.expression" or "args.items.0.name"

    def __str__(self) -> str:
        return f"{self.path}: {self.message}"


def validate(args: dict, schema: dict) -> list[ValidationError]:
    """Return a list of validation errors. Empty list means valid.

    We collect all errors at once rather than failing on the first —
    one structured message saves the model multiple recovery turns.
    """
    validator = Draft202012Validator(schema)
    errors: list[ValidationError] = []
    for err in validator.iter_errors(args):
        path = "args" + "".join(f".{p}" for p in err.absolute_path)
        errors.append(ValidationError(message=err.message, path=path))
    return errors
