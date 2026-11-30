class AuthError(RuntimeError):
    """EdStem credentials are missing, invalid, or expired."""


class NotFoundError(RuntimeError):
    """The requested EdStem resource was not found."""


class UpstreamError(RuntimeError):
    """EdStem could not provide a usable API response."""


class NoResults(RuntimeError):
    """No visible threads matched the requested filters."""
