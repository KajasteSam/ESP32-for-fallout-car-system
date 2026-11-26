import subprocess
from collections.abc import Callable, Sequence

from .contracts import ResponseProvenance
from .tts_common import prepare_speech_text


class EspeakTextToSpeech:
	"""Optional local TTS adapter for an installed espeak-ng executable."""

	def __init__(
		self,
		executable: str = "espeak-ng",
		runner: Callable[..., object] = subprocess.run,
	):
		self._executable = executable
		self._runner = runner

	def speak(
		self,
		text: str,
		*,
		provenance: ResponseProvenance,
		verified: bool,
	) -> None:
		message = prepare_speech_text(text, provenance, verified)
		command: Sequence[str] = (self._executable, message)
		self._runner(command, check=True)
