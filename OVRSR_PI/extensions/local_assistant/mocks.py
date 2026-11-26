from collections import deque
from typing import Iterable, Mapping

from .contracts import DataSnapshot, ResponseProvenance


class MockWakeWordProvider:
	def __init__(self, activations: Iterable[bool] = ()):
		self._activations = deque(activations)

	def wait_for_activation(self, timeout: float | None = None) -> bool:
		return self._activations.popleft() if self._activations else False


class MockSpeechToTextProvider:
	def __init__(self, transcripts: Iterable[str] = ()):
		self._transcripts = deque(transcripts)

	def transcribe(self) -> str:
		if not self._transcripts:
			raise RuntimeError("No mock transcript is queued.")
		return self._transcripts.popleft()


class MockTextToSpeechProvider:
	def __init__(self):
		self.spoken: list[str] = []
		self.provenance: list[ResponseProvenance] = []
		self.verified: list[bool] = []

	def speak(
		self,
		text: str,
		*,
		provenance: ResponseProvenance,
		verified: bool,
	) -> None:
		self.spoken.append(text)
		self.provenance.append(provenance)
		self.verified.append(verified)


class MockLanguageModelProvider:
	def __init__(self):
		self.prompts: list[str] = []

	def respond(self, user_text: str) -> str:
		self.prompts.append(user_text)
		return f"Mock local-model response to: {user_text}"


class MockTelemetryProvider:
	def __init__(
		self,
		telemetry: DataSnapshot | None = None,
		diagnostics: DataSnapshot | None = None,
	):
		self._telemetry = telemetry or DataSnapshot(
			"unavailable", "mock", message="No mock telemetry was supplied."
		)
		self._diagnostics = diagnostics or DataSnapshot(
			"unavailable", "mock", message="No mock diagnostics were supplied."
		)

	def get_current_telemetry(self) -> DataSnapshot:
		return self._telemetry

	def get_recent_diagnostics(self) -> DataSnapshot:
		return self._diagnostics


class MockMaintenanceHistoryProvider:
	source = "mock"

	def __init__(self, records: Iterable[Mapping[str, object]] = ()):
		self._records = [dict(record) for record in records]

	def list_records(
		self,
		limit: int = 100,
		offset: int = 0,
		*,
		newest_first: bool = True,
	) -> list["_MockRecord"]:
		records = list(reversed(self._records)) if newest_first else self._records
		return [_MockRecord(record) for record in records[offset : offset + limit]]

	def get_last_record(self) -> "_MockRecord | None":
		return _MockRecord(self._records[-1]) if self._records else None


class _MockRecord:
	def __init__(self, data: Mapping[str, object]):
		self._data = dict(data)

	def to_dict(self) -> dict[str, object]:
		return dict(self._data)
