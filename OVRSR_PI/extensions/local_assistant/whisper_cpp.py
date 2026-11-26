"""Local whisper.cpp adapter using an injected audio source, not a microphone API."""

import shutil
import subprocess
import tempfile
from collections.abc import Callable, Sequence
from os import PathLike
from pathlib import Path

from .contracts import SpeechToTextProvider
from .provider_config import WhisperCppConfig
from .provider_errors import (
	ProviderExecutionError,
	ProviderResponseError,
	ProviderTimeoutError,
	ProviderUnavailableError,
)
from .provider_utils import resolve_executable, subprocess_failure_detail, validate_model_file


_SUPPORTED_AUDIO_SUFFIXES = {".aac", ".flac", ".m4a", ".mp3", ".ogg", ".wav", ".webm"}
_WAV_SIGNATURES = {b"RIFF", b"RIFX", b"RF64"}
AudioInput = bytes | bytearray | memoryview | str | PathLike[str]


class WhisperCppSpeechToText(SpeechToTextProvider):
	"""Runs whisper.cpp against audio returned by an injected zero-argument source."""

	def __init__(
		self,
		config: WhisperCppConfig,
		audio_source: Callable[[], AudioInput],
		*,
		runner: Callable[..., object] = subprocess.run,
	):
		if not isinstance(config, WhisperCppConfig):
			raise TypeError("A WhisperCppConfig is required.")
		if not callable(audio_source):
			raise TypeError("audio_source must be a callable returning audio bytes or a file path.")
		if not callable(runner):
			raise TypeError("runner must be callable.")
		self._config = config
		self._executable = resolve_executable(config.executable, "whisper.cpp")
		self._model = validate_model_file(config.model_path, "Whisper")
		self._audio_source = audio_source
		self._runner = runner

	def transcribe(self) -> str:
		try:
			audio_input = self._audio_source()
		except OSError as error:
			raise ProviderUnavailableError("The configured local audio source is unavailable.") from error
		with tempfile.TemporaryDirectory(prefix="overseer-whisper-") as temporary_directory:
			temporary_root = Path(temporary_directory)
			audio_path = temporary_root / f"input{self._audio_suffix(audio_input)}"
			self._materialize_audio(audio_input, audio_path)
			output_prefix = temporary_root / "transcript"
			command: Sequence[str] = [
				self._executable,
				"-m",
				str(self._model),
				"-f",
				str(audio_path),
				"-otxt",
				"-of",
				str(output_prefix),
			]
			if self._config.language != "auto":
				command.extend(("-l", self._config.language))
			if self._config.threads is not None:
				command.extend(("-t", str(self._config.threads)))
			try:
				result = self._runner(
					command,
					capture_output=True,
					text=True,
					encoding="utf-8",
					errors="replace",
					timeout=self._config.timeout_seconds,
					check=False,
				)
			except subprocess.TimeoutExpired as error:
				raise ProviderTimeoutError("whisper.cpp transcription timed out.") from error
			except subprocess.SubprocessError as error:
				raise ProviderExecutionError("whisper.cpp process execution failed.") from error
			except OSError as error:
				raise ProviderUnavailableError("Could not start the configured whisper.cpp executable.") from error
			returncode = getattr(result, "returncode", None)
			if type(returncode) is not int:
				raise ProviderResponseError("whisper.cpp runner returned an invalid process result.")
			if returncode != 0:
				detail = subprocess_failure_detail(getattr(result, "stderr", None))
				raise ProviderExecutionError(f"whisper.cpp exited with status {returncode}: {detail}")
			transcript_path = output_prefix.with_suffix(".txt")
			if not transcript_path.is_file():
				raise ProviderResponseError("whisper.cpp completed without creating a transcript file.")
			try:
				transcript = transcript_path.read_text(encoding="utf-8").strip()
			except (OSError, UnicodeDecodeError) as error:
				raise ProviderResponseError("whisper.cpp transcript file could not be read as UTF-8.") from error
			if not transcript:
				raise ProviderResponseError("whisper.cpp returned an empty transcript.")
			if len(transcript) > 100_000:
				raise ProviderResponseError("whisper.cpp transcript exceeded the size limit.")
			return transcript

	def _materialize_audio(self, audio_input: object, destination: Path) -> None:
		if isinstance(audio_input, (bytes, bytearray, memoryview)):
			audio_bytes = bytes(audio_input)
			suffix = self._config.audio_suffix.lower()
			if not audio_bytes:
				raise ProviderResponseError("Audio input is empty.")
			if len(audio_bytes) > self._config.max_audio_bytes:
				raise ProviderResponseError("Audio input exceeds the configured size limit.")
			if suffix == ".wav":
				_validate_wav_header(audio_bytes)
			destination.write_bytes(audio_bytes)
			return
		if not isinstance(audio_input, (str, PathLike)):
			raise ProviderResponseError(
				"Audio source must return bytes or a path to a local audio file."
			)
		source_path = Path(audio_input).expanduser()
		if source_path.suffix.lower() not in _SUPPORTED_AUDIO_SUFFIXES:
			raise ProviderResponseError(
				f"Unsupported audio file type: {source_path.suffix or '(no extension)'}."
			)
		try:
			if not source_path.is_file():
				raise ProviderUnavailableError(
					f"Audio input file does not exist: {source_path}"
				)
			if source_path.stat().st_size == 0:
				raise ProviderResponseError("Audio input file is empty.")
			if source_path.stat().st_size > self._config.max_audio_bytes:
				raise ProviderResponseError("Audio input exceeds the configured size limit.")
			if source_path.suffix.lower() == ".wav":
				with source_path.open("rb") as source:
					header = source.read(12)
				_validate_wav_header(header)
			shutil.copyfile(source_path, destination)
		except OSError as error:
			raise ProviderUnavailableError("Could not read the configured audio input file.") from error

	def _audio_suffix(self, audio_input: object) -> str:
		if isinstance(audio_input, (bytes, bytearray, memoryview)):
			return self._config.audio_suffix.lower()
		if isinstance(audio_input, (str, PathLike)):
			suffix = Path(audio_input).suffix.lower()
			if suffix not in _SUPPORTED_AUDIO_SUFFIXES:
				raise ProviderResponseError(
					f"Unsupported audio file type: {suffix or '(no extension)'}."
				)
			return suffix
		raise ProviderResponseError(
			"Audio source must return bytes or a path to a local audio file."
		)


def _validate_wav_header(audio_bytes: bytes) -> None:
	if (
		len(audio_bytes) < 12
		or audio_bytes[:4] not in _WAV_SIGNATURES
		or audio_bytes[8:12] != b"WAVE"
	):
		raise ProviderResponseError("Audio input is not a valid WAV container.")
