"""Structured OpenEDA exceptions used by orchestration and plugins."""

class OpenEDAError(Exception):
    """Base class for expected user-facing OpenEDA failures."""


class ConfigurationError(OpenEDAError):
    pass


class ToolUnavailableError(OpenEDAError):
    pass


class ToolExecutionError(OpenEDAError):
    pass


class ParseError(OpenEDAError):
    pass


class FlowDependencyError(OpenEDAError):
    pass


class PlatformError(OpenEDAError):
    pass


class ValidationError(OpenEDAError):
    pass
