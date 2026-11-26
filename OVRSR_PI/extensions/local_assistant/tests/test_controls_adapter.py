import sys
import unittest
from types import ModuleType
from unittest.mock import patch


with patch.dict(sys.modules, {"pygame": ModuleType("pygame")}):
	from ovrsr.controls import apply_assistant_control
from ovrsr.state import create_initial_state


class ControlsAdapterTests(unittest.TestCase):
	def test_explicit_control_actions_update_only_the_requested_setting(self):
		cases = (
			("light_bar_on", "light_bar", True),
			("light_bar_off", "light_bar", False),
			("work_lights_on", "work_lights", True),
			("work_lights_off", "work_lights", False),
			("trailer_mode_on", "trailer_mode", True),
			("trailer_mode_off", "trailer_mode", False),
		)
		for action, key, value in cases:
			with self.subTest(action=action):
				state = create_initial_state(audio_ready=False)
				apply_assistant_control(state, action)
				self.assertIs(state[key], value)
				self.assertEqual(state["engine"], "STANDBY")

	def test_setting_an_already_matching_state_is_idempotent(self):
		state = create_initial_state(audio_ready=False)
		state["light_bar"] = True
		response = apply_assistant_control(state, "light_bar_on")
		self.assertTrue(state["light_bar"])
		self.assertIn("enabled", response)

	def test_night_operations_apply_and_restore_the_grouped_light_state(self):
		state = create_initial_state(audio_ready=False)
		apply_assistant_control(state, "night_ops_on")
		self.assertTrue(state["night_ops"])
		self.assertTrue(state["light_bar"])
		self.assertTrue(state["work_lights"])
		self.assertEqual(state["cabin_lights"], "AMBER")

		apply_assistant_control(state, "night_ops_off")
		self.assertFalse(state["night_ops"])
		self.assertFalse(state["light_bar"])
		self.assertFalse(state["work_lights"])
		self.assertEqual(state["cabin_lights"], "GREEN")
		self.assertNotIn("cabin_bar", state)

	def test_cabin_lights_cycle_using_existing_control_behavior(self):
		state = create_initial_state(audio_ready=False)
		response = apply_assistant_control(state, "cycle_cabin_lights")
		self.assertEqual(state["cabin_lights"], "AMBER")
		self.assertIn("amber", response)

	def test_engine_and_unknown_actions_are_never_applied(self):
		state = create_initial_state(audio_ready=False)
		for action in ("engine_on", "engine_off", "unknown"):
			with self.subTest(action=action):
				with self.assertRaises(ValueError):
					apply_assistant_control(state, action)
				self.assertEqual(state["engine"], "STANDBY")

	def test_invalid_state_is_reported_without_claiming_success(self):
		state = create_initial_state(audio_ready=False)
		state["light_bar"] = "on"
		with self.assertRaises(ValueError):
			apply_assistant_control(state, "light_bar_on")
		self.assertEqual(state["light_bar"], "on")


if __name__ == "__main__":
	unittest.main()
