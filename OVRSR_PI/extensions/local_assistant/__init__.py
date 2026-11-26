"""Standalone interfaces for the local Overseer assistant."""

from .assistant import AssistantTurn, LocalAssistant
from .contracts import ControlAction, DataSnapshot, Intent
from .local_llm import LocalLlamaCppProvider
from .intent import KeywordIntentInterpreter
from .piper_tts import FallbackTextToSpeechProvider, PiperTextToSpeech, with_espeak_fallback
from .provider_config import (
	LlamaCppConfig,
	PiperTTSConfig,
	TTSFallbackConfig,
	WhisperCppConfig,
)
from .provider_errors import (
	LocalProviderError,
	ProviderConfigurationError,
	ProviderExecutionError,
	ProviderInitializationError,
	ProviderResponseError,
	ProviderTimeoutError,
	ProviderUnavailableError,
)
from .tools import ReadOnlyToolset
from .worker import AssistantWorker, AssistantWorkerResult
from .whisper_cpp import WhisperCppSpeechToText

__all__ = [
	"AssistantTurn",
	"AssistantWorker",
	"AssistantWorkerResult",
	"ControlAction",
	"DataSnapshot",
	"FallbackTextToSpeechProvider",
	"Intent",
	"KeywordIntentInterpreter",
	"LlamaCppConfig",
	"LocalLlamaCppProvider",
	"LocalProviderError",
	"LocalAssistant",
	"PiperTTSConfig",
	"PiperTextToSpeech",
	"ProviderConfigurationError",
	"ProviderExecutionError",
	"ProviderInitializationError",
	"ProviderResponseError",
	"ProviderTimeoutError",
	"ProviderUnavailableError",
	"ReadOnlyToolset",
	"TTSFallbackConfig",
	"WhisperCppConfig",
	"WhisperCppSpeechToText",
	"with_espeak_fallback",
]
