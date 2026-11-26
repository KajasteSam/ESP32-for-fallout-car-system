from collections.abc import MutableMapping
import sys
import pygame
from ovrsr.audio import speak

def set_screen(state,name):
	state["current_screen"] = name
	speak(state, f"{name.lower()} screen")

def toggle_engine(state):
	state["engine"] = "RUNNING" if state["engine"] == "STANDBY" else "STANDBY"
	speak(state, "Engine engaged" if state["engine"] == "RUNNNG" else "Engine disengaged")

def toggle_light_bar(state, *, announce=True):
	state["light_bar"] = not state["light_bar"]
	if announce:
		speak(state, "Auxiliary illumination activated" if state["light_bar"] else "auxiliary illumination deactivated")

def toggle_work_lights(state, *, announce=True):
	state["work_lights"] = not state["work_lights"]
	if announce:
		speak(state, "Work illumination activated" if  state["work_lights"] else "Work illumination deactivated")

def toggle_trailer(state, *, announce=True):
	state["trailer_mode"] = not state["trailer_mode"]
	if announce:
		speak(state, "Trailer mode engaged" if state["trailer_mode"] else "Trailer mode disengaged")

def toggle_night_ops(state, *, announce=True):
	state["night_ops"] = not state["night_ops"]

	if state["night_ops"]:
		state["light_bar"] = True
		state["work_lights"] = True
		state["cabin_lights"] = "AMBER"
	else:
		state["light_bar"] = False
		state["work_lights"] = False
		state["cabin_lights"] = "GREEN"
	if announce:
		speak(state, "Night operations enabled" if state["night_ops"] else "Night operations disabled")

def cycle_cabin_lights(state, *, announce=True):
	options = ["GREEN", "AMBER", "RED", "OFF"]
	index = options.index(state["cabin_lights"])
	state["cabin_lights"] = options[(index + 1) % len(options)]
	if announce:
		speak(state, f"Cabin lights set to {state['cabin_lights'].lower()}")


def apply_assistant_control(state: MutableMapping[str, object], action: str) -> str:
	"""Apply one explicit allowlisted assistant action to application state."""
	actions = {
		"light_bar_on": ("light_bar", True, toggle_light_bar),
		"light_bar_off": ("light_bar", False, toggle_light_bar),
		"work_lights_on": ("work_lights", True, toggle_work_lights),
		"work_lights_off": ("work_lights", False, toggle_work_lights),
		"trailer_mode_on": ("trailer_mode", True, toggle_trailer),
		"trailer_mode_off": ("trailer_mode", False, toggle_trailer),
		"night_ops_on": ("night_ops", True, toggle_night_ops),
		"night_ops_off": ("night_ops", False, toggle_night_ops),
	}
	if action == "cycle_cabin_lights":
		cycle_cabin_lights(state, announce=False)
		return f"Cabin lights set to {state['cabin_lights'].lower()}."
	if action not in actions:
		raise ValueError(f"Unsupported assistant control action: {action}")
	key, desired_state, toggle = actions[action]
	if type(state.get(key)) is not bool:
		raise ValueError(f"Application state has an invalid {key} value.")
	if state[key] != desired_state:
		toggle(state, announce=False)
	return f"{key.replace('_', ' ').capitalize()} {'enabled' if desired_state else 'disabled'}."

def show_status(state):
	speak(state, "System operational, Overseer")

def handle_key(key,state):
	if key == pygame.K_ESCAPE:
		speak(state, "Goodbye Overseer")
		pygame.quit()
		sys.exit()

	if key == pygame.K_m:
		set_screen(state, "MAIN")
	elif key == pygame.K_l:
		if state["current_screen"] == "LIGHTING":
			toggle_light_bar(state)
		else:
			set_screen(state, "LIGHTING")
	elif key == pygame.K_d:
		set_screen(state, "DIAGNOSTICS")
	elif key == pygame.K_g:
		set_screen(state, "SETTINGS")
	elif key == pygame.K_s:
		show_status(state)
	elif key == pygame.K_e:
		toggle_engine(state)
	elif key == pygame.K_t:
		toggle_trailer(state)
	elif key == pygame.K_n:
		toggle_night_ops(state)
	elif key == pygame.K_w:
		toggle_work_lights(state)
	elif key == pygame.K_c:
		cycle_cabin_lights(state)
