"""Process exit codes (docs/13 §3). Every ``ih`` command uses these."""

from enum import IntEnum


class ExitCode(IntEnum):
    OK = 0
    VALIDATION_ERROR = 2
    REFUSED_BY_POLICY = 3
    BUDGET_EXHAUSTED = 4
    UNCERTAIN_PENDING = 5
    INTEGRITY_FAILURE = 6
