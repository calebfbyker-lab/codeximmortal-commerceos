class CommerceError(Exception):
    """Base class; code is stable for callers and tests."""
    code = "error"

class Conflict(CommerceError):
    code = "conflict"

class NotFound(CommerceError):
    code = "not_found"

class Denied(CommerceError):
    code = "denied"

class Invalid(CommerceError):
    code = "invalid"
