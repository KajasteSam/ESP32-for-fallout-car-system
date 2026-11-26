"""Local Piper TTS adapter with an explicit optional provider fallback."""

import logging
import subprocess
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path

from .contracts import ResponseProvenance, TextToSpeechProvider
from .espeak_tts import EspeakTextToSpeech
from .provider_config import PiperTTSConfig, TTSFallbackConfig
from .provider_errors import (
	LocalProviderError,
	ProviderExecutionError,
	ProviderInitializationError,
	ProviderTimeoutError,
	ProviderUnavailableError,
)
from .provider_utils import resolve_executable, subprocess_failure_detail, validate_model_file
from .tts_common import prepare_speech_text


_LOGGER = logging.getLogger(__name__)


class PiperTextToSpeech(TextToSpeechProvider):
	"""Synthesizes local speech with Piper and plays the generated WAV file."""

	def __init__(
		self,
		config: PiperTTSConfig,
		*,
		runner: Callable[..., object] = subprocess.run,
	):
		if not isinstance(config, PiperTTSConfig):
			raise TypeError("A PiperTTSConfig is required.")
		if not callable(runner):
			raise TypeError("runner must be callable.")
		self._config = config
		self._executable = resolve_executable(config.executable, "Piper")
		self._player = resolve_executable(config.player_executable, "Audio player")
		self._model = validate_model_file(config.model_path, "Piper voice")
		self._model_config = Path(f"{self._model}.json")
		if not self._model_config.is_file():
			raise ProviderInitializationError(
				f"Piper voice configuration file was not found: {self._model_config}"
			)
		self._runner = runner

	def speak(
		self,
		text: str,
		*,
		provenance: ResponseProvenance,
		verified: bool,
	) -> None:
		speech_text = prepare_speech_text(text, provenance, verified)
		with tempfile.TemporaryDirectory(prefix="overseer-piper-") as temporary_directory:
			wave_path = Path(temporary_directory) / "speech.wav"
			synthesis_command: Sequence[str] = [
				self._executable,
				"--model",
				str(self._model),
				"--output_file",
				str(wave_path),
			]
			try:
				synthesis = self._runner(
					synthesis_command,
					input=speech_text,
					capture_output=True,
					text=True,
					encoding="utf-8",
					timeout=self._config.timeout_seconds,
					check=False,
				)
			except subprocess.TimeoutExpired as error:
				raise ProviderTimeoutError("Piper speech synthesis timed out.") from error
			except subprocess.SubprocessError as error:
				raise ProviderExecutionError("Piper speech synthesis process failed.") from error
			except OSError as error:
				raise ProviderUnavailableError("Could not start the configured Piper executable.") from error
			_check_process_result(synthesis, "Piper")
			try:
				has_wave_output = wave_path.is_file() and wave_path.stat().st_size > 0
			except OSError as error:
				raise ProviderExecutionError("Could not inspect Piper's generated WAV output.") from error
			if not has_wave_output:
				raise ProviderExecutionError("Piper did not create a non-empty WAV output.")

			try:
				playback = self._runner(
					[self._player, str(wave_path)],
					capture_output=True,
					text=True,
					encoding="utf-8",
					timeout=self._config.timeout_seconds,
					check=False,
				)
			except subprocess.TimeoutExpired as error:
				raise ProviderTimeoutError("Local audio playback timed out.") from error
			except subprocess.SubprocessError as error:
				raise ProviderExecutionError("Local audio playback process failed.") from error
			except OSError as error:
				raise ProviderUnavailableError("Could not start the configured local audio player.") from error
			_check_process_result(playback, "Local audio player")


class FallbackTextToSpeechProvider(TextToSpeechProvider):
	"""Uses a fallback TTS provider only when explicitly enabled in configuration."""

	def __init__(
		self,
		primary: TextToSpeechProvider,
		fallback: TextToSpeechProvider | None,
		config: TTSFallbackConfig,
	):
		if not callable(getattr(primary, "speak", None)):
			raise TypeError("primary must implement TextToSpeechProvider.")
		if fallback is not None and not callable(getattr(fallback, "speak", None)):
			raise TypeError("fallback must implement TextToSpeechProvider.")
		if not isinstance(config, TTSFallbackConfig):
			raise TypeError("A TTSFallbackConfig is required.")
		if config.enabled and fallback is None:
			raise ProviderInitializationError(
				"TTS fallback is enabled but no fallback provider was configured."
			)
		self._primary = primary
		self._fallback = fallback
		self._config = config

	def speak(
		self,
		text: str,
		*,
		provenance: ResponseProvenance,
		verified: bool,
	) -> None:
		try:
			self._primary.speak(text, provenance=provenance, verified=verified)
		except (LocalProviderError, OSError, subprocess.SubprocessError) as primary_error:
			if not self._config.enabled or self._fallback is None:
				raise
			_LOGGER.warning(
				"Primary local TTS failed; explicitly configured fallback is being used: %s",
				primary_error,
			)
			try:
				self._fallback.speak(text, provenance=provenance, verified=verified)
			except (LocalProviderError, OSError, subprocess.SubprocessError) as fallback_error:
				raise ProviderExecutionError(
					"Primary TTS failed and the configured fallback also failed: "
					+ str(fallback_error)
				) from fallback_error


def with_espeak_fallback(
	primary: TextToSpeechProvider,
	*,
	enabled: bool = False,
	executable: str = "espeak-ng",
	runner: Callable[..., object] = subprocess.run,
) -> FallbackTextToSpeechProvider:
	"""Wrap a primary provider with an explicitly enabled or disabled espeak-ng fallback."""
	if type(enabled) is not bool:
		raise ValueError("TTS fallback enabled must be a boolean.")
	fallback = EspeakTextToSpeech(executable=executable, runner=runner) if enabled else None
	return FallbackTextToSpeechProvider(
		primary,
		fallback,
		TTSFallbackConfig(enabled=enabled),
	)


def _check_process_result(result: object, label: str) -> None:
	returncode = getattr(result, "returncode", None)
	if type(returncode) is not int:
		raise ProviderExecutionError(f"{label} runner returned an invalid process result.")
	if returncode != 0:
		detail = subprocess_failure_detail(getattr(result, "stderr", None))
		raise ProviderExecutionError(f"{label} exited with status {returncode}: {detail}")
