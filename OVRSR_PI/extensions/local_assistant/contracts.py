from dataclasses import dataclass
from typing import Literal, Mapping, Protocol, Sequence


ControlAction = Literal[
	"light_bar_on",
	"light_bar_off",
	"work_lights_on",
	"work_lights_off",
	"trailer_mode_on",
	"trailer_mode_off",
	"night_ops_on",
	"night_ops_off",
	"cycle_cabin_lights",
]

DataStatus = Literal["available", "stale", "unavailable", "invalid"]
ResponseProvenance = Literal[
	"sensor_data",
	"maintenance_database",
	"general_llm",
	"unverified",
	"control_request",
]


@dataclass(frozen=True)
class DataSnapshot:
	status: DataStatus
	source: str
	data: Mapping[str, object] | None = None
	observed_at: str | None = None
	message: str | None = None
	simulated: bool = False


@dataclass(frozen=True)
class Intent:
	kind: Literal["chat", "tool", "control", "unverified"]
	tool_name: str | None = None
	arguments: Mapping[str, object] | None = None
	requested_field: str | None = None
	maintenance_filter: str | None = None
	reason: str | None = None
	control_action: ControlAction | None = None

	def __post_init__(self):
		if self.kind not in ("chat", "tool", "control", "unverified"):
			raise ValueError("Intent kind must be 'chat', 'tool', 'control', or 'unverified'.")
		if self.kind == "tool" and not self.tool_name:
			raise ValueError("Tool intents must name a tool.")
		if self.kind != "tool" and self.tool_name is not None:
			raise ValueError("Only tool intents can name a tool.")
		if self.kind == "control" and self.control_action not in _CONTROL_ACTIONS:
			raise ValueError("Control intents must name an allowlisted action.")
		if self.kind != "control" and self.control_action is not None:
			raise ValueError("Only control intents can name a control action.")
		if self.arguments is not None and not isinstance(self.arguments, Mapping):
			raise TypeError("Intent arguments must be a mapping.")
		if self.requested_field is not None and self.tool_name != "get_current_telemetry":
			raise ValueError("Requested sensor fields require the telemetry tool.")
		if self.maintenance_filter is not None and self.tool_name != "get_maintenance_history":
			raise ValueError("Maintenance filters require the history tool.")


class WakeWordProvider(Protocol):
	def wait_for_activation(self, timeout: float | None = None) -> bool:
		"""Wait up to timeout seconds for activation; providers must honor finite timeouts."""


class SpeechToTextProvider(Protocol):
	def transcribe(self) -> str:
		"""Transcribe one utterance using a local recognizer."""


class TextToSpeechProvider(Protocol):
	def speak(
		self,
		text: str,
		*,
		provenance: ResponseProvenance,
		verified: bool,
	) -> None:
		"""Speak text with an explicit data-source and verification cue."""


class LanguageModelProvider(Protocol):
	def respond(self, user_text: str) -> str:
		"""Generate a conversational response with a local model."""


class IntentInterpreter(Protocol):
	def interpret(self, user_text: str) -> Intent:
		"""Return a supported chat, read-only tool, control, or unverified intent."""


_CONTROL_ACTIONS = frozenset(
	{
		"light_bar_on",
		"light_bar_off",
		"work_lights_on",
		"work_lights_off",
		"trailer_mode_on",
		"trailer_mode_off",
		"night_ops_on",
		"night_ops_off",
		"cycle_cabin_lights",
	}
)


class TelemetryProvider(Protocol):
	def get_current_telemetry(self) -> DataSnapshot:
		"""Return measured telemetry and its provenance, or an explicit unavailable state."""

	def get_recent_diagnostics(self) -> DataSnapshot:
		"""Return diagnostic data and its provenance, or an explicit unavailable state."""


class MaintenanceRecordView(Protocol):
	def to_dict(self) -> dict[str, object]:
		"""Return a JSON-compatible representation of a persisted maintenance record."""


class MaintenanceHistoryProvider(Protocol):
	source: str

	def list_records(
		self,
		limit: int = 100,
		offset: int = 0,
		*,
		newest_first: bool = True,
	) -> Sequence[MaintenanceRecordView]:
		"""Return a page of persisted maintenance records in the requested order."""

	def get_last_record(self) -> MaintenanceRecordView | None:
		"""Return the latest persisted maintenance record, if any."""
