"""Validated, standalone configuration for local assistant providers."""

import ipaddress
import math
import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

from .provider_errors import ProviderConfigurationError


_AUDIO_SUFFIXES = {".aac", ".flac", ".m4a", ".mp3", ".ogg", ".wav", ".webm"}


@dataclass(frozen=True)
class LlamaCppConfig:
	"""OpenAI-compatible llama.cpp server settings restricted to loopback."""

	endpoint_url: str = "http://127.0.0.1:8080/v1/chat/completions"
	model: str = "local"
	timeout_seconds: float = 30.0
	max_tokens: int = 256
	temperature: float = 0.2
	top_p: float = 0.95

	def __post_init__(self) -> None:
		_validate_loopback_endpoint(self.endpoint_url)
		_validate_text(self.model, "Model name", 256)
		_validate_timeout(self.timeout_seconds)
		if type(self.max_tokens) is not int or self.max_tokens < 1:
			raise ProviderConfigurationError("max_tokens must be a positive integer.")
		_validate_finite_range(self.temperature, "temperature", 0.0, 2.0)
		_validate_finite_range(self.top_p, "top_p", 0.0, 1.0, lower_exclusive=True)


@dataclass(frozen=True)
class WhisperCppConfig:
	"""Local whisper.cpp command and input limits."""

	model_path: Path | str
	executable: str = "whisper-cli"
	timeout_seconds: float = 120.0
	language: str = "auto"
	threads: int | None = None
	audio_suffix: str = ".wav"
	max_audio_bytes: int = 100 * 1024 * 1024

	def __post_init__(self) -> None:
		object.__setattr__(self, "model_path", _validate_path(self.model_path, "Whisper model"))
		_validate_text(self.executable, "Whisper executable", 1024)
		_validate_timeout(self.timeout_seconds)
		_validate_text(self.language, "Whisper language", 32)
		if self.threads is not None and (type(self.threads) is not int or self.threads < 1):
			raise ProviderConfigurationError("threads must be a positive integer when specified.")
		if not isinstance(self.audio_suffix, str) or self.audio_suffix.lower() not in _AUDIO_SUFFIXES:
			raise ProviderConfigurationError(
				f"audio_suffix must be one of: {', '.join(sorted(_AUDIO_SUFFIXES))}."
			)
		if type(self.max_audio_bytes) is not int or self.max_audio_bytes < 1:
			raise ProviderConfigurationError("max_audio_bytes must be a positive integer.")


@dataclass(frozen=True)
class PiperTTSConfig:
	"""Local Piper model, executable, playback command, and timeout."""

	model_path: Path | str
	executable: str = "piper"
	player_executable: str = "aplay"
	timeout_seconds: float = 120.0

	def __post_init__(self) -> None:
		object.__setattr__(self, "model_path", _validate_path(self.model_path, "Piper voice model"))
		_validate_text(self.executable, "Piper executable", 1024)
		_validate_text(self.player_executable, "Audio player executable", 1024)
		_validate_timeout(self.timeout_seconds)


@dataclass(frozen=True)
class TTSFallbackConfig:
	"""Explicit opt-in for falling back from a primary local TTS provider."""

	enabled: bool = False

	def __post_init__(self) -> None:
		if type(self.enabled) is not bool:
			raise ProviderConfigurationError("TTS fallback enabled must be a boolean.")


def _validate_loopback_endpoint(endpoint_url: str) -> None:
	if not isinstance(endpoint_url, str) or not endpoint_url.strip():
		raise ProviderConfigurationError("llama.cpp endpoint_url must be a non-empty URL.")
	if endpoint_url != endpoint_url.strip() or any(character.isspace() for character in endpoint_url):
		raise ProviderConfigurationError("llama.cpp endpoint_url cannot contain whitespace.")
	try:
		parsed = urlsplit(endpoint_url)
		port = parsed.port
	except ValueError as error:
		raise ProviderConfigurationError("llama.cpp endpoint_url has an invalid port or URL.") from error
	if parsed.scheme != "http" or parsed.hostname is None:
		raise ProviderConfigurationError(
			"llama.cpp endpoint_url must use HTTP and a localhost or loopback address."
		)
	if parsed.username is not None or parsed.password is not None:
		raise ProviderConfigurationError("Credentials are not supported in the local endpoint URL.")
	if parsed.query or parsed.fragment or not parsed.path.startswith("/"):
		raise ProviderConfigurationError(
			"llama.cpp endpoint_url must be a local API path without query or fragment."
		)
	if port is not None and not 1 <= port <= 65535:
		raise ProviderConfigurationError("llama.cpp endpoint port must be between 1 and 65535.")
	hostname = parsed.hostname.casefold()
	is_loopback = hostname == "localhost"
	if not is_loopback:
		try:
			is_loopback = ipaddress.ip_address(hostname).is_loopback
		except ValueError:
			is_loopback = False
	if not is_loopback:
		raise ProviderConfigurationError(
			"llama.cpp endpoint must resolve syntactically to localhost or a loopback IP."
		)


def _validate_timeout(value: object) -> None:
	if isinstance(value, bool) or not isinstance(value, (int, float)):
		raise ProviderConfigurationError("timeout_seconds must be a finite positive number.")
	try:
		valid = math.isfinite(value) and value > 0
	except OverflowError:
		valid = False
	if not valid:
		raise ProviderConfigurationError("timeout_seconds must be a finite positive number.")


def _validate_finite_range(
	value: object,
	label: str,
	minimum: float,
	maximum: float,
	*,
	lower_exclusive: bool = False,
) -> None:
	if isinstance(value, bool) or not isinstance(value, (int, float)):
		raise ProviderConfigurationError(f"{label} must be a finite number.")
	try:
		is_finite = math.isfinite(value)
	except OverflowError:
		is_finite = False
	lower_valid = value > minimum if lower_exclusive else value >= minimum
	if not is_finite or not lower_valid or value > maximum:
		bracket = "(" if lower_exclusive else "["
		raise ProviderConfigurationError(
			f"{label} must be in the range {bracket}{minimum}, {maximum}]."
		)


def _validate_path(value: object, label: str) -> Path:
	if not isinstance(value, (str, os.PathLike)) or not str(value).strip():
		raise ProviderConfigurationError(f"{label} path must be a non-empty path.")
	if "\0" in str(value):
		raise ProviderConfigurationError(f"{label} path cannot contain a NUL character.")
	return Path(value).expanduser()


def _validate_text(value: object, label: str, maximum_length: int) -> None:
	if not isinstance(value, str) or not value.strip() or len(value) > maximum_length:
		raise ProviderConfigurationError(
			f"{label} must be non-empty text of at most {maximum_length} characters."
		)
	if "\0" in value:
		raise ProviderConfigurationError(f"{label} cannot contain a NUL character.")
