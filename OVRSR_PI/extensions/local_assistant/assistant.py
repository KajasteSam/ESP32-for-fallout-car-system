import math
from dataclasses import dataclass
from typing import Mapping

from .contracts import (
	ControlAction,
	Intent,
	IntentInterpreter,
	LanguageModelProvider,
	ResponseProvenance,
	SpeechToTextProvider,
	TextToSpeechProvider,
	WakeWordProvider,
)
from .intent import is_allowlisted_general_conversation, resolve_control_action
from .tools import ReadOnlyToolset


_SENSOR_LABELS = {
	"engine_state": ("engine state", ""),
	"rpm": ("engine speed", "rpm"),
	"engine_temperature_c": ("engine temperature", "°C"),
	"coolant_temperature_c": ("coolant temperature", "°C"),
	"oil_temperature_c": ("oil temperature", "°C"),
	"battery_voltage_v": ("battery voltage", "V"),
	"speed_kmh": ("vehicle speed", "km/h"),
}

_CONTROL_ACTION_LABELS = {
	"light_bar_on": "turn on the light bar",
	"light_bar_off": "turn off the light bar",
	"work_lights_on": "turn on the work lights",
	"work_lights_off": "turn off the work lights",
	"trailer_mode_on": "enable trailer mode",
	"trailer_mode_off": "disable trailer mode",
	"night_ops_on": "enable night operations",
	"night_ops_off": "disable night operations",
	"cycle_cabin_lights": "cycle the cabin lights",
}


@dataclass(frozen=True)
class AssistantTurn:
	text: str
	source: str
	generated: bool
	provenance: ResponseProvenance
	verified: bool
	tool_name: str | None = None
	tool_result: Mapping[str, object] | None = None
	control_action: ControlAction | None = None


class LocalAssistant:
	def __init__(
		self,
		wake_word: WakeWordProvider,
		speech_to_text: SpeechToTextProvider,
		intent_interpreter: IntentInterpreter,
		language_model: LanguageModelProvider,
		text_to_speech: TextToSpeechProvider,
		tools: ReadOnlyToolset,
	):
		self._wake_word = wake_word
		self._speech_to_text = speech_to_text
		self._intent_interpreter = intent_interpreter
		self._language_model = language_model
		self._text_to_speech = text_to_speech
		self._tools = tools

	def listen_once(self, *, wake_timeout: float | None = None) -> AssistantTurn | None:
		if wake_timeout is not None:
			if isinstance(wake_timeout, bool) or not isinstance(wake_timeout, (int, float)):
				raise TypeError("Wake-word timeout must be numeric.")
			if not math.isfinite(wake_timeout) or wake_timeout < 0:
				raise ValueError("Wake-word timeout must be finite and non-negative.")
		if not self._wake_word.wait_for_activation(timeout=wake_timeout):
			return None
		return self.handle_transcript(self._speech_to_text.transcribe())

	def handle_transcript(self, transcript: str) -> AssistantTurn:
		if not isinstance(transcript, str):
			raise TypeError("Transcript must be text.")
		user_text = transcript.strip()
		if not user_text:
			raise ValueError("Transcript cannot be empty.")
		if len(user_text) > 4000:
			raise ValueError("Transcript exceeds the 4000-character limit.")

		intent = self._intent_interpreter.interpret(user_text)
		if not isinstance(intent, Intent):
			raise TypeError("Intent interpreters must return an Intent.")
		if intent.kind == "unverified":
			turn = self._unverified_turn(
				intent.reason or "I cannot verify that vehicle-specific information."
			)
		elif intent.kind == "tool":
			turn = self._handle_tool_intent(intent)
		elif intent.kind == "control":
			action = resolve_control_action(user_text)
			if action is None or action != intent.control_action:
				turn = self._unverified_turn(
					"I cannot safely verify that control request."
				)
			else:
				turn = AssistantTurn(
					text=f"Control request queued for application handling: {_CONTROL_ACTION_LABELS[action]}.",
					source="assistant_control_request",
					generated=False,
					provenance="control_request",
					verified=False,
					control_action=action,
				)
		elif not is_allowlisted_general_conversation(user_text):
			turn = self._unverified_turn(
				"I cannot safely classify that request. Please ask a supported vehicle-data "
				"question or use a supported general-conversation request."
			)
		else:
			reply = self._language_model.respond(user_text)
			if not isinstance(reply, str) or not reply.strip():
				raise ValueError("The local language model returned an empty response.")
			turn = AssistantTurn(
				text=reply.strip(),
				source="local_model",
				generated=True,
				provenance="general_llm",
				verified=False,
			)

		self._text_to_speech.speak(
			turn.text,
			provenance=turn.provenance,
			verified=turn.verified,
		)
		return turn

	def _handle_tool_intent(self, intent: Intent) -> AssistantTurn:
		tool_name = intent.tool_name
		if tool_name is None:
			raise ValueError("Tool intent is missing a tool name.")
		result = self._tools.invoke(tool_name, intent.arguments)
		if result["status"] != "available":
			return self._unverified_turn(
				"I cannot verify that information. "
				+ str(result.get("message") or "The required data is unavailable or invalid."),
				tool_name=tool_name,
				tool_result=result,
			)

		data = result["data"]
		if tool_name == "get_current_telemetry":
			if not isinstance(data, Mapping):
				return self._invalid_tool_turn(tool_name, result)
			if intent.requested_field is not None:
				if intent.requested_field not in data:
					message = (
						f"The requested {intent.requested_field} sensor reading is missing."
					)
					return self._unverified_turn(
						f"I cannot verify the requested {intent.requested_field} reading; "
						"the sensor did not provide it.",
						tool_name=tool_name,
						tool_result=_as_unavailable(result, message),
					)
				text = _format_sensor_value(intent.requested_field, data[intent.requested_field])
			else:
				text = "Measured vehicle readings: " + "; ".join(
					_format_sensor_value(field, value) for field, value in data.items()
				)
			return self._verified_turn(text, "sensor_data", tool_name, result)

		if tool_name == "get_recent_diagnostics":
			if not isinstance(data, Mapping) or not isinstance(data.get("events"), list):
				return self._invalid_tool_turn(tool_name, result)
			events = data["events"]
			if not events:
				return self._verified_turn(
					"The diagnostic provider reports no recent diagnostic events.",
					"sensor_data",
					tool_name,
					result,
				)
			summaries = [
				f"{event['code']} ({event['severity']}): {event['message']}"
				for event in events
			]
			return self._verified_turn(
				"Recorded diagnostic events: " + "; ".join(summaries),
				"sensor_data",
				tool_name,
				result,
			)

		if tool_name == "get_last_maintenance_record":
			if not isinstance(data, Mapping):
				return self._invalid_tool_turn(tool_name, result)
			return self._verified_turn(
				_format_maintenance_record(data),
				"maintenance_database",
				tool_name,
				result,
			)

		if tool_name == "get_maintenance_history":
			if not isinstance(data, list):
				return self._invalid_tool_turn(tool_name, result)
			records = data
			if intent.maintenance_filter:
				records = [
					record for record in records
					if _matches_maintenance_filter(record, intent.maintenance_filter)
				]
				if not records:
					return self._unverified_turn(
						"I cannot verify that maintenance event; no matching record was found "
						"in the available maintenance history.",
						tool_name=tool_name,
						tool_result=_as_unavailable(result, "No matching maintenance record was found."),
					)
			if not records:
				return self._verified_turn(
					"The maintenance database contains no recorded maintenance entries.",
					"maintenance_database",
					tool_name,
					result,
				)
			record = records[-1]
			if not isinstance(record, Mapping):
				return self._invalid_tool_turn(tool_name, result)
			text = (
				f"The maintenance database contains {len(records)} matching record(s). "
				+ _format_maintenance_record(record)
			)
			return self._verified_turn(text, "maintenance_database", tool_name, result)

		raise PermissionError(f"Assistant has no response handler for tool: {tool_name}")

	def _verified_turn(
		self,
		text: str,
		provenance: ResponseProvenance,
		tool_name: str,
		result: Mapping[str, object],
	) -> AssistantTurn:
		turn = AssistantTurn(
			text=text,
			source="read_only_tool",
			generated=False,
			provenance=provenance,
			verified=True,
			tool_name=tool_name,
			tool_result=result,
		)
		return turn

	def _unverified_turn(
		self,
		text: str,
		*,
		tool_name: str | None = None,
		tool_result: Mapping[str, object] | None = None,
	) -> AssistantTurn:
		turn = AssistantTurn(
			text=text,
			source="unverified",
			generated=False,
			provenance="unverified",
			verified=False,
			tool_name=tool_name,
			tool_result=tool_result,
		)
		return turn

	def _invalid_tool_turn(self, tool_name: str, result: Mapping[str, object]) -> AssistantTurn:
		invalid_result = _as_unavailable(result, "The tool returned an invalid response shape.")
		return self._unverified_turn(
			"I cannot verify that information because the tool response was invalid.",
			tool_name=tool_name,
			tool_result=invalid_result,
		)


def _format_sensor_value(field: str, value: object) -> str:
	label, unit = _SENSOR_LABELS[field]
	return f"{label}: {value}{' ' + unit if unit else ''}"


def _format_maintenance_record(record: Mapping[str, object]) -> str:
	mileage = (
		f" at {record['mileage']:,} km"
		if record["mileage"] is not None
		else " (mileage not recorded)"
	)
	return (
		f"The maintenance database records {record['maintenance_type']} on "
		f"{record['service_date']}{mileage}: {record['description']}."
	)


def _matches_maintenance_filter(record: object, filter_text: str) -> bool:
	if not isinstance(record, Mapping):
		return False
	values = [
		record.get("maintenance_type", ""),
		record.get("description", ""),
		*record.get("parts_used", []),
	]
	searchable = " ".join(str(value) for value in values).casefold()
	terms = {
		"oil": ("oil", "öljy"),
	}.get(filter_text, (filter_text,))
	return any(term in searchable for term in terms)


def _as_unavailable(result: Mapping[str, object], message: str) -> dict[str, object]:
	unavailable = dict(result)
	unavailable.update(
		status="unavailable",
		provenance="unverified",
		data=None,
		message=message,
	)
	return unavailable
