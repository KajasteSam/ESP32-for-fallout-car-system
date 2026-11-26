import time
import unittest
from datetime import datetime, timezone
from threading import Event

from local_assistant.assistant import LocalAssistant
from local_assistant.contracts import DataSnapshot, Intent
from local_assistant.intent import (
	KeywordIntentInterpreter,
	is_allowlisted_general_conversation,
	resolve_control_action,
)
from local_assistant.mocks import (
	MockLanguageModelProvider,
	MockMaintenanceHistoryProvider,
	MockSpeechToTextProvider,
	MockTelemetryProvider,
	MockTextToSpeechProvider,
	MockWakeWordProvider,
)
from local_assistant.espeak_tts import EspeakTextToSpeech
from local_assistant.tools import ReadOnlyToolset
from local_assistant.worker import AssistantWorker


_NOW = datetime(2026, 10, 31, 12, 0, tzinfo=timezone.utc)


class LocalAssistantTests(unittest.TestCase):
	def make_assistant(
		self,
		*,
		wake=(True,),
		transcripts=("hello",),
		telemetry=None,
		maintenance=None,
		language_model=None,
		interpreter=None,
	):
		self.tts = MockTextToSpeechProvider()
		self.llm = language_model or MockLanguageModelProvider()
		self.tools = ReadOnlyToolset(
			telemetry or MockTelemetryProvider(),
			maintenance or MockMaintenanceHistoryProvider(),
			clock=lambda: _NOW,
		)
		return LocalAssistant(
			MockWakeWordProvider(wake),
			MockSpeechToTextProvider(transcripts),
			interpreter or KeywordIntentInterpreter(),
			self.llm,
			self.tts,
			self.tools,
		)

	def test_wake_word_runs_local_chat_pipeline(self):
		assistant = self.make_assistant()
		turn = assistant.listen_once()
		self.assertEqual(turn.source, "local_model")
		self.assertEqual(turn.provenance, "general_llm")
		self.assertTrue(turn.generated)
		self.assertFalse(turn.verified)
		self.assertEqual(self.tts.spoken, [turn.text])
		self.assertEqual(self.tts.provenance, ["general_llm"])
		self.assertEqual(self.tts.verified, [False])

	def test_no_wake_word_does_not_transcribe_or_speak(self):
		assistant = self.make_assistant(wake=(False,), transcripts=())
		self.assertIsNone(assistant.listen_once(wake_timeout=0.1))
		self.assertEqual(self.tts.spoken, [])

	def test_current_engine_temperature_uses_sensor_data(self):
		snapshot = DataSnapshot(
			"available",
			"engine_sensors",
			{"engine_temperature_c": 88.5},
			"2026-10-31T12:00:00+00:00",
		)
		assistant = self.make_assistant(telemetry=MockTelemetryProvider(telemetry=snapshot))
		turn = assistant.handle_transcript("What is the current engine temperature?")
		self.assertEqual(turn.tool_name, "get_current_telemetry")
		self.assertEqual(turn.provenance, "sensor_data")
		self.assertTrue(turn.verified)
		self.assertIn("88.5 °C", turn.text)
		self.assertEqual(self.tts.provenance, ["sensor_data"])
		self.assertEqual(self.llm.prompts, [])

	def test_missing_requested_sensor_returns_unverified_not_model_text(self):
		snapshot = DataSnapshot(
			"available",
			"engine_sensors",
			{"coolant_temperature_c": 82.0},
			"2026-10-31T12:00:00+00:00",
		)
		assistant = self.make_assistant(telemetry=MockTelemetryProvider(telemetry=snapshot))
		turn = assistant.handle_transcript("What is the current engine temperature?")
		self.assertEqual(turn.provenance, "unverified")
		self.assertFalse(turn.verified)
		self.assertIn("cannot verify", turn.text)
		self.assertEqual(turn.tool_result["status"], "unavailable")
		self.assertEqual(self.llm.prompts, [])

	def test_stale_sensor_snapshot_is_not_spoken_as_current(self):
		snapshot = DataSnapshot(
			"available",
			"engine_sensors",
			{"engine_temperature_c": 88.5},
			"2026-10-31T11:58:00+00:00",
		)
		assistant = self.make_assistant(telemetry=MockTelemetryProvider(telemetry=snapshot))
		turn = assistant.handle_transcript("What is the current engine temperature?")
		self.assertEqual(turn.provenance, "unverified")
		self.assertIsNone(turn.tool_result["data"])
		self.assertIn("cannot verify", turn.text)
		self.assertEqual(self.llm.prompts, [])

	def test_explicitly_simulated_sensor_data_is_not_verified(self):
		snapshot = DataSnapshot(
			"available",
			"simulator",
			{"engine_temperature_c": 88.5},
			"2026-10-31T12:00:00+00:00",
			simulated=True,
		)
		assistant = self.make_assistant(telemetry=MockTelemetryProvider(telemetry=snapshot))
		turn = assistant.handle_transcript("What is the current engine temperature?")
		self.assertEqual(turn.provenance, "unverified")
		self.assertFalse(turn.verified)
		self.assertEqual(turn.tool_result["status"], "unavailable")
		self.assertIsNone(turn.tool_result["data"])
		self.assertEqual(self.llm.prompts, [])
		self.assertEqual(self.tts.verified, [False])

	def test_invalid_sensor_value_or_timestamp_is_rejected(self):
		for snapshot in (
			DataSnapshot(
				"available",
				"engine_sensors",
				{"engine_temperature_c": float("nan")},
				"2026-10-31T12:00:00+00:00",
			),
			DataSnapshot(
				"available",
				"engine_sensors",
				{"engine_temperature_c": 88.5},
				"2026-10-31T12:00:00",
			),
		):
			with self.subTest(snapshot=snapshot):
				result = ReadOnlyToolset(
					MockTelemetryProvider(telemetry=snapshot),
					clock=lambda: _NOW,
				).get_current_telemetry()
				self.assertEqual(result["status"], "invalid")
				self.assertIsNone(result["data"])

	def test_oil_change_question_uses_maintenance_history_filter(self):
		records = [
			maintenance_record(1, "2025-03-10", 100000, "Oil service", "Oil and filter change"),
			maintenance_record(2, "2026-05-10", 110000, "Brake service", "Replaced brake pads"),
			maintenance_record(3, "2026-07-10", 112000, "Oil service", "Changed engine oil"),
		]
		assistant = self.make_assistant(
			maintenance=MockMaintenanceHistoryProvider(records),
		)
		turn = assistant.handle_transcript("When did I last change the oil?")
		self.assertEqual(turn.tool_name, "get_maintenance_history")
		self.assertEqual(turn.provenance, "maintenance_database")
		self.assertIn("2026-07-10", turn.text)
		self.assertNotIn("2026-05-10", turn.text)
		self.assertEqual(self.llm.prompts, [])

	def test_last_recorded_maintenance_uses_latest_record(self):
		assistant = self.make_assistant(
			maintenance=MockMaintenanceHistoryProvider(
				[
					maintenance_record(1, "2025-03-10", 100000, "Oil service", "Oil and filter change"),
					maintenance_record(2, "2026-05-10", 110000, "Brake service", "Replaced brake pads"),
				]
			),
		)
		turn = assistant.handle_transcript("When was the last recorded maintenance?")
		self.assertEqual(turn.tool_name, "get_last_maintenance_record")
		self.assertEqual(turn.provenance, "maintenance_database")
		self.assertIn("2026-05-10", turn.text)

	def test_maintenance_without_mileage_is_reported_without_invention(self):
		assistant = self.make_assistant(
			maintenance=MockMaintenanceHistoryProvider(
				[
					maintenance_record(
						1,
						"2026-05-10",
						None,
						"Inspection",
						"Checked vehicle",
						parts_used=[],
					)
				]
			),
		)
		turn = assistant.handle_transcript("When was the last recorded maintenance?")
		self.assertEqual(turn.provenance, "maintenance_database")
		self.assertIn("mileage not recorded", turn.text)
		self.assertNotIn("km", turn.text)
		self.assertEqual(self.llm.prompts, [])

	def test_no_matching_or_missing_maintenance_record_is_unverified(self):
		for records, question in (
			([], "When was the last recorded maintenance?"),
			(
				[
					maintenance_record(
						1,
						"2026-05-10",
						110000,
						"Brake service",
						"Replaced brake pads",
						parts_used=[],
					)
				],
				"When did I last change the oil?",
			),
		):
			with self.subTest(question=question):
				assistant = self.make_assistant(maintenance=MockMaintenanceHistoryProvider(records))
				turn = assistant.handle_transcript(question)
				self.assertEqual(turn.provenance, "unverified")
				self.assertIn("cannot verify", turn.text)
				self.assertEqual(self.llm.prompts, [])

	def test_malformed_maintenance_record_is_unverified(self):
		assistant = self.make_assistant(
			maintenance=MockMaintenanceHistoryProvider([{"service_date": "bad"}])
		)
		turn = assistant.handle_transcript("When was the last recorded maintenance?")
		self.assertEqual(turn.provenance, "unverified")
		self.assertEqual(turn.tool_result["status"], "invalid")
		self.assertEqual(self.llm.prompts, [])

	def test_engine_system_explanation_is_ambiguous_and_fails_closed(self):
		assistant = self.make_assistant()
		turn = assistant.handle_transcript("How does an engine cooling system work?")
		self.assertEqual(turn.provenance, "unverified")
		self.assertFalse(turn.verified)
		self.assertEqual(self.tts.provenance, ["unverified"])
		self.assertEqual(self.llm.prompts, [])

	def test_intent_classifier_only_allows_explicit_general_conversation(self):
		interpreter = KeywordIntentInterpreter()
		for request in (
			"hello",
			"How are you?",
			"Thank you!",
			"What can you do?",
			"mitä kuuluu",
		):
			with self.subTest(request=request):
				self.assertTrue(is_allowlisted_general_conversation(request))
				self.assertEqual(interpreter.interpret(request).kind, "chat")

		for request in (
			"What are common issues with a 2012 Subaru Forester?",
			"What does code P0420 mean?",
			"How does an engine cooling system work?",
			"What is the capital of Finland?",
			"What is my car's range?",
		):
			with self.subTest(request=request):
				self.assertFalse(is_allowlisted_general_conversation(request))
				self.assertEqual(interpreter.interpret(request).kind, "unverified")

	def test_explicit_control_requests_are_queued_without_calling_the_llm(self):
		requests = (
			("turn on the light bar", "light_bar_on"),
			("sammuta valopalkki", "light_bar_off"),
			("work lights on", "work_lights_on"),
			("työvalot pois", "work_lights_off"),
			("enable trailer mode", "trailer_mode_on"),
			("perävaunutila pois", "trailer_mode_off"),
			("enable night ops", "night_ops_on"),
			("yötoiminnot pois", "night_ops_off"),
			("cycle cabin lights", "cycle_cabin_lights"),
		)
		interpreter = KeywordIntentInterpreter()
		for request, expected_action in requests:
			with self.subTest(request=request):
				self.assertEqual(resolve_control_action(request), expected_action)
				self.assertEqual(interpreter.interpret(request).control_action, expected_action)
				assistant = self.make_assistant()
				turn = assistant.handle_transcript(request)
				self.assertEqual(turn.control_action, expected_action)
				self.assertEqual(turn.provenance, "control_request")
				self.assertFalse(turn.verified)
				self.assertEqual(self.tts.provenance, ["control_request"])
				self.assertEqual(self.tts.verified, [False])
				self.assertEqual(self.llm.prompts, [])

	def test_ambiguous_control_requests_and_engine_commands_fail_closed(self):
		for request in (
			"turn on the lights",
			"turn on the engine",
			"enable trailer mode and start the engine",
		):
			with self.subTest(request=request):
				assistant = self.make_assistant()
				turn = assistant.handle_transcript(request)
				self.assertEqual(turn.provenance, "unverified")
				self.assertIsNone(turn.control_action)
				self.assertEqual(self.llm.prompts, [])

	def test_custom_interpreter_cannot_invent_or_change_control_action(self):
		assistant = self.make_assistant(interpreter=_WrongControlInterpreter())
		turn = assistant.handle_transcript("turn on the light bar")
		self.assertEqual(turn.provenance, "unverified")
		self.assertIsNone(turn.control_action)
		self.assertEqual(self.llm.prompts, [])

	def test_only_allowlisted_general_conversation_reaches_llm(self):
		for request in (
			"hello",
			"How are you?",
			"Thank you!",
			"What can you do?",
		):
			with self.subTest(request=request):
				assistant = self.make_assistant()
				turn = assistant.handle_transcript(request)
				self.assertEqual(turn.provenance, "general_llm")
				self.assertEqual(self.llm.prompts, [request])

	def test_unclassified_vehicle_and_ambiguous_requests_fail_closed(self):
		for request in (
			"What are common issues with a 2012 Subaru Forester?",
			"Could it handle a long trip?",
			"Could that same problem happen again?",
			"How do I charge it?",
			"How often should I change the oil?",
			"What does code P0420 mean?",
			"What is the capital of Finland?",
			"Could my alternatr be failing?",
		):
			with self.subTest(request=request):
				assistant = self.make_assistant()
				turn = assistant.handle_transcript(request)
				self.assertEqual(turn.provenance, "unverified")
				self.assertFalse(turn.verified)
				self.assertTrue(turn.text.lower().startswith("i cannot"))
				self.assertEqual(self.llm.prompts, [])

	def test_unavailable_and_invalid_telemetry_never_reach_llm(self):
		snapshots = (
			DataSnapshot(
				"unavailable",
				"engine_sensors",
				message="The provider has no current reading.",
			),
			DataSnapshot(
				"available",
				"engine_sensors",
				{"engine_temperature_c": float("nan")},
				"2026-10-31T12:00:00+00:00",
			),
		)
		for snapshot in snapshots:
			with self.subTest(status=snapshot.status, data=snapshot.data):
				assistant = self.make_assistant(
					telemetry=MockTelemetryProvider(telemetry=snapshot),
				)
				turn = assistant.handle_transcript("What is the current engine temperature?")
				self.assertEqual(turn.provenance, "unverified")
				self.assertFalse(turn.verified)
				self.assertEqual(self.llm.prompts, [])

	def test_diagnostic_question_uses_read_only_tool_not_llm(self):
		snapshot = DataSnapshot(
			"available",
			"diagnostic_events",
			{
				"events": [
					{
						"code": "P0420",
						"message": "Catalyst system efficiency below threshold",
						"severity": "medium",
						"occurred_at": "2026-10-31T11:55:00+00:00",
					}
				]
			},
			"2026-10-31T12:00:00+00:00",
		)
		assistant = self.make_assistant(
			telemetry=MockTelemetryProvider(diagnostics=snapshot),
		)
		turn = assistant.handle_transcript("Show recent diagnostics.")
		self.assertEqual(turn.tool_name, "get_recent_diagnostics")
		self.assertEqual(turn.provenance, "sensor_data")
		self.assertTrue(turn.verified)
		self.assertEqual(self.llm.prompts, [])

	def test_unrecognized_vehicle_question_fails_closed(self):
		assistant = self.make_assistant()
		turn = assistant.handle_transcript("How is my engine doing?")
		self.assertEqual(turn.provenance, "unverified")
		self.assertIn("cannot verify", turn.text)
		self.assertEqual(self.llm.prompts, [])

	def test_vehicle_question_cannot_be_routed_to_llm_by_custom_chat_interpreter(self):
		assistant = self.make_assistant(interpreter=_AlwaysChatInterpreter())
		for question in (
			"How is my alternator voltage?",
			"How is it running?",
			"What did I do last time?",
			"What are common issues with a 2012 Subaru Forester?",
			"Could that same problem happen again?",
		):
			with self.subTest(question=question):
				turn = assistant.handle_transcript(question)
				self.assertEqual(turn.provenance, "unverified")
				self.assertFalse(turn.verified)
				self.assertIn("cannot safely classify", turn.text.lower())
		self.assertEqual(self.llm.prompts, [])

	def test_unknown_tools_and_arguments_are_rejected(self):
		tools = ReadOnlyToolset()
		with self.assertRaises(PermissionError):
			tools.invoke("delete_record", {})
		with self.assertRaises(PermissionError):
			tools.invoke("control_vehicle", {})
		with self.assertRaises(ValueError):
			tools.invoke("get_current_telemetry", {"sensor": "rpm"})

	def test_tool_definitions_have_specific_output_schemas(self):
		definitions = {definition.name: definition for definition in ReadOnlyToolset().definitions}
		telemetry_schema = definitions["get_current_telemetry"].output_schema
		history_schema = definitions["get_maintenance_history"].output_schema
		last_schema = definitions["get_last_maintenance_record"].output_schema
		self.assertIn("engine_temperature_c", telemetry_schema["properties"]["data"]["properties"])
		self.assertIn(
			"maintenance_type",
			history_schema["properties"]["data"]["items"]["properties"],
		)
		self.assertEqual(
			history_schema["properties"]["data"]["items"]["properties"]["mileage"]["type"],
			["integer", "null"],
		)
		self.assertIn(
			"oneOf",
			history_schema["properties"]["data"]["items"]["properties"]["service_date"],
		)
		self.assertIn("oneOf", last_schema["properties"]["data"])

	def test_intent_validation(self):
		with self.assertRaises(ValueError):
			Intent("chat", tool_name="get_current_telemetry")
		with self.assertRaises(ValueError):
			Intent("control")
		with self.assertRaises(ValueError):
			Intent("control", control_action="start_engine")

	def test_espeak_tts_speaks_with_provenance_and_rejects_mismatches(self):
		commands = []
		tts = EspeakTextToSpeech(runner=lambda command, check: commands.append((command, check)))
		tts.speak("Cooling systems move heat.", provenance="general_llm", verified=False)
		self.assertIn("not vehicle measurements", commands[0][0][1])
		self.assertTrue(commands[0][1])
		with self.assertRaises(ValueError):
			tts.speak("RPM is 800.", provenance="sensor_data", verified=False)
		tts.speak(
			"Control request queued.",
			provenance="control_request",
			verified=False,
		)
		self.assertIn("pending application execution", commands[1][0][1])
		with self.assertRaises(ValueError):
			tts.speak("Action completed.", provenance="control_request", verified=True)


class AssistantWorkerTests(unittest.TestCase):
	def test_worker_delivers_results_and_stops_cleanly(self):
		assistant = build_assistant()
		worker = AssistantWorker(assistant)
		worker.start()
		request_id = worker.submit_transcript("hello")
		result = wait_for_result(worker, request_id)
		self.assertIsNone(result.error_type)
		self.assertEqual(result.turn.provenance, "general_llm")
		self.assertTrue(worker.stop(wait=True, timeout=1))
		self.assertFalse(worker.is_running)

	def test_worker_surfaces_provider_errors_and_remains_usable(self):
		assistant = build_assistant(language_model=_FailOnceLanguageModel())
		worker = AssistantWorker(assistant)
		worker.start()
		request_id = worker.submit_transcript("hello")
		result = wait_for_result(worker, request_id)
		self.assertEqual(result.error_type, "RuntimeError")
		self.assertIn("offline model failed", result.error_message)
		next_request_id = worker.submit_transcript("thanks")
		next_result = wait_for_result(worker, next_request_id)
		self.assertIsNone(next_result.error_type)
		self.assertEqual(next_result.turn.provenance, "general_llm")
		self.assertTrue(worker.stop(wait=True, timeout=1))

	def test_worker_listen_timeout_is_a_delivered_nonblocking_result(self):
		assistant = build_assistant(wake=(False,))
		worker = AssistantWorker(assistant)
		worker.start()
		request_id = worker.submit_listen(wake_timeout=0.05)
		result = wait_for_result(worker, request_id)
		self.assertIsNone(result.error_type)
		self.assertIsNone(result.turn)
		self.assertTrue(worker.stop(wait=True, timeout=1))

	def test_worker_rejects_submission_before_start_and_after_stop(self):
		assistant = build_assistant()
		worker = AssistantWorker(assistant)
		with self.assertRaises(RuntimeError):
			worker.submit_transcript("hello")
		worker.start()
		self.assertTrue(worker.stop(wait=True, timeout=1))
		with self.assertRaises(RuntimeError):
			worker.submit_transcript("hello")

	def test_worker_shutdown_is_bounded_and_cancels_pending_requests(self):
		started = Event()
		release = Event()
		worker = AssistantWorker(
			build_assistant(language_model=_BlockingLanguageModel(started, release))
		)
		worker.start()
		first_id = worker.submit_transcript("hello")
		self.assertTrue(started.wait(1))
		pending_id = worker.submit_transcript("thanks")

		start_time = time.monotonic()
		self.assertFalse(worker.stop(wait=True, timeout=0.01))
		self.assertLess(time.monotonic() - start_time, 0.5)
		release.set()
		self.assertTrue(worker.stop(wait=True, timeout=1))
		results = {result.request_id: result for result in worker.poll_results()}
		self.assertIsNone(results[first_id].error_type)
		self.assertEqual(results[pending_id].error_type, "WorkerStopped")


class _FailOnceLanguageModel:
	def __init__(self):
		self.calls = 0

	def respond(self, user_text):
		self.calls += 1
		if self.calls == 1:
			raise RuntimeError("offline model failed")
		return f"Model response to: {user_text}"

class _BlockingLanguageModel:
	def __init__(self, started, release):
		self.started = started
		self.release = release

	def respond(self, user_text):
		self.started.set()
		if not self.release.wait(5):
			raise TimeoutError("Test did not release the blocked model.")
		return f"Model response to: {user_text}"


class _AlwaysChatInterpreter:
	def interpret(self, user_text: str) -> Intent:
		if not isinstance(user_text, str):
			raise TypeError("Test interpreter expects text.")
		return Intent("chat")


class _WrongControlInterpreter:
	def interpret(self, user_text: str) -> Intent:
		return Intent("control", control_action="light_bar_off")


def build_assistant(*, wake=(True,), language_model=None, interpreter=None):
	return LocalAssistant(
		MockWakeWordProvider(wake),
		MockSpeechToTextProvider(("hello",)),
		interpreter or KeywordIntentInterpreter(),
		language_model or MockLanguageModelProvider(),
		MockTextToSpeechProvider(),
		ReadOnlyToolset(clock=lambda: _NOW),
	)


def wait_for_result(worker, request_id, timeout=2):
	deadline = time.monotonic() + timeout
	while time.monotonic() < deadline:
		for result in worker.poll_results():
			if result.request_id == request_id:
				return result
		time.sleep(0.005)
	raise AssertionError(f"Worker did not deliver request {request_id} before timeout.")


def maintenance_record(
	record_id,
	service_date,
	mileage,
	maintenance_type,
	description,
	parts_used=None,
):
	return {
		"record_id": record_id,
		"service_date": service_date,
		"mileage": mileage,
		"maintenance_type": maintenance_type,
		"description": description,
		"parts_used": ["oil filter"] if parts_used is None else parts_used,
		"notes": "",
		"created_at": "2026-10-31T12:00:00+00:00",
		"updated_at": "2026-10-31T12:00:00+00:00",
	}


if __name__ == "__main__":
	unittest.main()
