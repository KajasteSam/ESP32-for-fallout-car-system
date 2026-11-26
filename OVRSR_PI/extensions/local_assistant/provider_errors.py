"""Errors raised by the optional local AI provider adapters."""


class LocalProviderError(RuntimeError):
	"""Base class for failures from a configured local provider."""


class ProviderConfigurationError(LocalProviderError):
	"""Raised when adapter configuration is invalid."""


class ProviderInitializationError(LocalProviderError):
	"""Raised when a configured local executable or model is unavailable."""


class ProviderUnavailableError(LocalProviderError):
	"""Raised when a local provider cannot be reached or started."""


class ProviderTimeoutError(LocalProviderError):
	"""Raised when a local provider exceeds its configured timeout."""


class ProviderExecutionError(LocalProviderError):
	"""Raised when a local provider reports a generation/transcription failure."""


class ProviderResponseError(LocalProviderError):
	"""Raised when a local provider returns malformed or empty output."""
