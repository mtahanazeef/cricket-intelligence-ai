class NotFoundError(Exception):
    pass


class UnavailableError(Exception):
    """A required model/provider/data is not available (maps to HTTP 503)."""
