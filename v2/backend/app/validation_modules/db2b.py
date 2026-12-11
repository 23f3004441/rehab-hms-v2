"""DB-2B validation rules: exercise defaults, lab turnaround, pay component amount."""
from __future__ import annotations

from app.core.validation import validate_whole_int


def _int_rule(minimum: int, maximum: int, label: str, max_length: int) -> tuple:
    return (
        lambda v: validate_whole_int(v, minimum=minimum, maximum=maximum, field_label=label),
        {
            "kind": "integer",
            "min": minimum,
            "max": maximum,
            "max_length": max_length,
            "step": 1,
            "html_type": "text",
            "input_mode": "numeric",
            "filter_mode": "digits",
            "message": f"Enter a whole number between {minimum} and {maximum}.",
        },
    )


RULES = {
    "default_sets": _int_rule(1, 50, "Default sets", 2),
    "default_reps": _int_rule(1, 500, "Default reps", 3),
    "turnaround_hours": _int_rule(1, 2160, "Turnaround hours", 4),
}
