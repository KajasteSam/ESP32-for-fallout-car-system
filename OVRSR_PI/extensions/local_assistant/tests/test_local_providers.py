import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError, URLError

from local_assistant.espeak_tts import EspeakTextToSpeech
from local_assistant.local_llm import LocalLlamaCppProvider
from local_assistant.piper_tts import (
	FallbackTextToSpeechProvider,
	PiperTextToSpeech,
	with_espeak_fallback,
)
from local_assistant.provider_config import (
	LlamaCppConfig,
	PiperTTSConfig,
	TTSFallbackConfig,
	WhisperCppConfig,
)
from local_assistant.provider_errors import (
	ProviderConfigurationError,
	ProviderExecutionError,
	ProviderInitializationError,
	ProviderResponseError,
	ProviderTimeoutError,
	ProviderUnavailableError,
)
from local_assistant.whisper_cpp import WhisperCppSpeechToText


class LlamaCppProviderTests(unittest.TestCase):
	def setUp(self):
		self.config = LlamaCppConfig(
			endpoint_url="http://127.0.0.1:8080/v1/chat/completions",
			model="test-local-model",
			timeout_seconds=4.5,
			max_tokens=77,
			temperature=0.4,
			top_p=0.8,
		)
		self.provider = LocalLlamaCppProvider(self.config)

	def test_success_posts_configured_generation_options_to_localhost(self):
		response = _HttpResponse(
			200,
			{
				"choices": [
					{"message": {"role": "assistant", "content": " Local answer "}}
				]
			},
		)
		opener = _FakeOpener(response=response)
		self.provider._opener = opener

		self.assertEqual(self.provider.respond("Explain the cooling system."), "Local answer")
		request, timeout = opener.calls[0]
		payload = json.loads(request.data)
		self.assertEqual(request.full_url, self.config.endpoint_url)
		self.assertEqual(timeout, 4.5)
		self.assertEqual(payload["model"], "test-local-model")
		self.assertEqual(payload["messages"][0]["content"], "Explain the cooling system.")
		self.assertEqual(payload["max_tokens"], 77)
		self.assertEqual(payload["temperature"], 0.4)
		self.assertEqual(payload["top_p"], 0.8)
		self.assertFalse(payload["stream"])

	def test_construction_does_not_assume_server_is_running(self):
		self.assertTrue(callable(self.provider.respond))

	def test_unavailable_and_timeout_are_reported_without_fallback(self):
		opener = _FakeOpener(error=URLError(ConnectionRefusedError("refused")))
		self.provider._opener = opener
		with self.assertRaises(ProviderUnavailableError):
			self.provider.respond("Explain a general concept.")
		self.assertEqual(len(opener.calls), 1)

		self.provider._opener = _FakeOpener(error=TimeoutError("timed out"))
		with self.assertRaises(ProviderTimeoutError):
			self.provider.respond("Explain a general concept.")

	def test_http_generation_error_and_redirect_are_not_followed(self):
		self.provider._opener = _FakeOpener(response=_HttpResponse(500, {"error": "failed"}))
		with self.assertRaises(ProviderExecutionError):
			self.provider.respond("Explain a general concept.")

		redirect = HTTPError(
			self.config.endpoint_url,
			302,
			"redirect",
			{"Location": "https://example.invalid"},
			None,
		)
		self.provider._opener = _FakeOpener(error=redirect)
		with self.assertRaises(ProviderExecutionError):
			self.provider.respond("Explain a general concept.")

	def test_malformed_and_empty_responses_are_rejected(self):
		for body in (
			b"not-json",
			json.dumps([]).encode(),
			json.dumps({"choices": []}).encode(),
			json.dumps({"choices": [{"message": {"content": " "}}]}).encode(),
			json.dumps({"choices": [{"message": {"content": None}}]}).encode(),
		):
			with self.subTest(body=body):
				self.provider._opener = _FakeOpener(response=_HttpResponse(200, body))
				with self.assertRaises(ProviderResponseError):
					self.provider.respond("Explain a general concept.")

		self.provider._opener = _FakeOpener(
			response=_HttpResponse(200, {"error": {"message": "model failed"}})
		)
		with self.assertRaises(ProviderExecutionError):
			self.provider.respond("Explain a general concept.")

	def test_configuration_rejects_non_loopback_and_invalid_generation_values(self):
		for endpoint in (
			"https://127.0.0.1:8080/v1/chat/completions",
			"http://192.0.2.1:8080/v1/chat/completions",
			"http://localhost.example:8080/v1/chat/completions",
			"http://user:password@localhost:8080/v1/chat/completions",
			"http://localhost:8080/v1/chat/completions?redirect=1",
		):
			with self.subTest(endpoint=endpoint):
				with self.assertRaises(ProviderConfigurationError):
					LlamaCppConfig(endpoint_url=endpoint)
		with self.assertRaises(ProviderConfigurationError):
			LlamaCppConfig(temperature=float("nan"))


class WhisperCppProviderTests(unittest.TestCase):
	def setUp(self):
		self.temp_dir = tempfile.TemporaryDirectory()
		self.root = Path(self.temp_dir.name)
		self.model_path = self.root / "whisper-model.bin"
		self.model_path.write_bytes(b"local test model")
		self.config = WhisperCppConfig(
			model_path=self.model_path,
			executable=sys.executable,
			language="en",
			threads=2,
			timeout_seconds=3,
		)

	def tearDown(self):
		self.temp_dir.cleanup()

	def test_transcribes_audio_and_cleans_temporary_files(self):
		calls = []

		def runner(command, **kwargs):
			calls.append((list(command), kwargs))
			audio_path = Path(command[command.index("-f") + 1])
			output_prefix = Path(command[command.index("-of") + 1])
			self.assertTrue(audio_path.is_file())
			self.assertTrue(audio_path.read_bytes().startswith(b"RIFF"))
			output_prefix.with_suffix(".txt").write_text("recognized words", encoding="utf-8")
			return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

		provider = WhisperCppSpeechToText(
			self.config,
			audio_source=lambda: b"RIFF" + b"\x00\x00\x00\x00" + b"WAVE" + b"audio",
			runner=runner,
		)
		self.assertEqual(provider.transcribe(), "recognized words")
		command, kwargs = calls[0]
		self.assertIn(str(self.model_path), command)
		self.assertIn("-l", command)
		self.assertIn("en", command)
		self.assertIn("-t", command)
		self.assertEqual(kwargs["timeout"], 3)
		self.assertFalse(Path(command[command.index("-f") + 1]).exists())
		self.assertFalse(Path(command[command.index("-of") + 1] + ".txt").exists())

	def test_transcribes_a_local_audio_file_without_modifying_it(self):
		audio_path = self.root / "recording.wav"
		audio_path.write_bytes(b"RIFF" + b"\x00\x00\x00\x00" + b"WAVE" + b"audio")
		temporary_paths = []

		def runner(command, **kwargs):
			input_path = Path(command[command.index("-f") + 1])
			temporary_paths.append(input_path)
			self.assertNotEqual(input_path, audio_path)
			self.assertEqual(input_path.read_bytes(), audio_path.read_bytes())
			Path(command[command.index("-of") + 1] + ".txt").write_text("file transcript", encoding="utf-8")
			return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

		provider = WhisperCppSpeechToText(self.config, lambda: audio_path, runner=runner)
		self.assertEqual(provider.transcribe(), "file transcript")
		self.assertTrue(audio_path.is_file())
		self.assertFalse(temporary_paths[0].exists())

	def test_missing_executable_or_model_fails_during_initialization(self):
		with self.assertRaises(ProviderInitializationError):
			WhisperCppSpeechToText(
				WhisperCppConfig(
					model_path=self.model_path,
					executable=str(self.root / "missing-whisper"),
				),
				lambda: b"",
			)
		with self.assertRaises(ProviderInitializationError):
			WhisperCppSpeechToText(
				WhisperCppConfig(model_path=self.root / "missing-model.bin", executable=sys.executable),
				lambda: b"",
			)

	def test_invalid_audio_timeout_nonzero_and_malformed_output(self):
		unused_runner = lambda *_args, **_kwargs: self.fail("runner should not be called")
		provider = WhisperCppSpeechToText(self.config, lambda: b"not audio", runner=unused_runner)
		with self.assertRaises(ProviderResponseError):
			provider.transcribe()

		provider = WhisperCppSpeechToText(
			self.config,
			lambda: b"RIFF" + b"\x00\x00\x00\x00" + b"WAVE" + b"audio",
			runner=lambda command, **kwargs: (_ for _ in ()).throw(
				subprocess.TimeoutExpired(command, kwargs["timeout"])
			),
		)
		with self.assertRaises(ProviderTimeoutError):
			provider.transcribe()

		with self.assertRaises(ProviderExecutionError):
			WhisperCppSpeechToText(
				self.config,
				lambda: b"RIFF" + b"\x00\x00\x00\x00" + b"WAVE" + b"audio",
				runner=lambda command, **kwargs: subprocess.CompletedProcess(
					command, 2, stdout="", stderr="decoder error"
				),
			).transcribe()

		with self.assertRaises(ProviderResponseError):
			WhisperCppSpeechToText(
				self.config,
				lambda: b"RIFF" + b"\x00\x00\x00\x00" + b"WAVE" + b"audio",
				runner=lambda command, **kwargs: subprocess.CompletedProcess(
					command, 0, stdout="", stderr=""
				),
			).transcribe()


class PiperTTSProviderTests(unittest.TestCase):
	def setUp(self):
		self.temp_dir = tempfile.TemporaryDirectory()
		self.root = Path(self.temp_dir.name)
		self.model_path = self.root / "voice.onnx"
		self.model_path.write_bytes(b"local voice model")
		Path(f"{self.model_path}.json").write_text("{}", encoding="utf-8")
		self.config = PiperTTSConfig(
			model_path=self.model_path,
			executable=sys.executable,
			player_executable=sys.executable,
			timeout_seconds=2,
		)

	def tearDown(self):
		self.temp_dir.cleanup()

	def test_synthesizes_and_plays_with_provenance_cue_and_cleans_temp_file(self):
		calls = []

		def runner(command, **kwargs):
			calls.append((list(command), kwargs))
			if "--output_file" in command:
				Path(command[command.index("--output_file") + 1]).write_bytes(b"wav data")
			else:
				wav_path = Path(command[1])
				self.assertTrue(wav_path.is_file())
			return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

		provider = PiperTextToSpeech(self.config, runner=runner)
		provider.speak(
			"Oil temperature is 80 degrees.",
			provenance="sensor_data",
			verified=True,
		)
		synthesis_command, synthesis_kwargs = calls[0]
		self.assertEqual(synthesis_kwargs["input"], "Measured sensor data. Oil temperature is 80 degrees.")
		self.assertEqual(synthesis_kwargs["timeout"], 2)
		wave_path = Path(synthesis_command[synthesis_command.index("--output_file") + 1])
		self.assertFalse(wave_path.exists())
		self.assertEqual(len(calls), 2)

	def test_missing_executable_model_or_model_configuration_fails_initialization(self):
		with self.assertRaises(ProviderInitializationError):
			PiperTextToSpeech(
				PiperTTSConfig(
					model_path=self.model_path,
					executable=str(self.root / "missing-piper"),
					player_executable=sys.executable,
				)
			)
		with self.assertRaises(ProviderInitializationError):
			PiperTextToSpeech(
				PiperTTSConfig(
					model_path=self.root / "missing.onnx",
					executable=sys.executable,
					player_executable=sys.executable,
				)
			)
		Path(f"{self.model_path}.json").unlink()
		with self.assertRaises(ProviderInitializationError):
			PiperTextToSpeech(self.config)

	def test_synthesis_timeout_and_nonzero_exit_are_reported(self):
		provider = PiperTextToSpeech(
			self.config,
			runner=lambda command, **kwargs: (_ for _ in ()).throw(
				subprocess.TimeoutExpired(command, kwargs["timeout"])
			),
		)
		with self.assertRaises(ProviderTimeoutError):
			provider.speak("Hello.", provenance="general_llm", verified=False)

		provider = PiperTextToSpeech(
			self.config,
			runner=lambda command, **kwargs: subprocess.CompletedProcess(
				command, 3, stdout="", stderr="synthesis failed"
			),
		)
		with self.assertRaises(ProviderExecutionError):
			provider.speak("Hello.", provenance="general_llm", verified=False)

	def test_invalid_provenance_is_rejected_before_subprocess(self):
		provider = PiperTextToSpeech(
			self.config,
			runner=lambda *args, **kwargs: self.fail("runner should not be called"),
		)
		with self.assertRaises(ValueError):
			provider.speak("Unverified.", provenance="sensor_data", verified=False)


class TTSFallbackTests(unittest.TestCase):
	def test_espeak_fallback_is_opt_in_and_forwards_provenance(self):
		primary = _FailingTTS()
		fallback_calls = []
		def espeak_runner(command, check):
			fallback_calls.append((command, check))

		fallback = EspeakTextToSpeech(
			runner=espeak_runner
		)
		disabled = FallbackTextToSpeechProvider(
			primary,
			fallback,
			TTSFallbackConfig(enabled=False),
		)
		with self.assertRaises(ProviderUnavailableError):
			disabled.speak("Hello.", provenance="general_llm", verified=False)
		self.assertEqual(fallback_calls, [])

		enabled = with_espeak_fallback(primary, enabled=True, runner=espeak_runner)
		with self.assertLogs("local_assistant.piper_tts", level="WARNING"):
			enabled.speak(
				"Vehicle data unavailable.",
				provenance="unverified",
				verified=False,
			)
		self.assertIn("I cannot verify this information.", fallback_calls[0][0][1])
		self.assertTrue(fallback_calls[0][1])
		self.assertEqual(
			primary.calls,
			[
				("Hello.", "general_llm", False),
				("Vehicle data unavailable.", "unverified", False),
			],
		)

	def test_enabling_fallback_requires_a_fallback_provider(self):
		with self.assertRaises(ProviderInitializationError):
			FallbackTextToSpeechProvider(
				_FailingTTS(),
				None,
				TTSFallbackConfig(enabled=True),
			)


class _HttpResponse:
	def __init__(self, status, body):
		self.status = status
		self.body = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")

	def __enter__(self):
		return self

	def __exit__(self, _exc_type, _exc_value, _traceback):
		return False

	def read(self, size=-1):
		return self.body[:size]


class _FakeOpener:
	def __init__(self, *, response=None, error=None):
		self.response = response
		self.error = error
		self.calls = []

	def open(self, request, timeout):
		self.calls.append((request, timeout))
		if self.error is not None:
			raise self.error
		return self.response


class _FailingTTS:
	def __init__(self):
		self.calls = []

	def speak(self, text, *, provenance, verified):
		self.calls.append((text, provenance, verified))
		raise ProviderUnavailableError("Piper is unavailable.")


if __name__ == "__main__":
	unittest.main()
