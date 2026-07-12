import sys
import pygame
from ovrsr.audio import speak

def set_screen(state,name):
	state["current_screen"] = name
	speak(state, f"{name.lower()} screen")

def toggle_engine(state):
	state["engine"] = "RUNNING" if state["engine"] == "STANDBY" else "STANDBY"
	speak(state, "Engine engaged" if state["engine"] == "RUNNNG" else "Engine disengaged")

def toggle_light_bar(state):
	state["light_bar"] = not state["light_bar"]
	speak(state, "Auxiliary illumination activated" if state["light_bar"] else "auxiliary illumination deactivated")

def toggle_work_lights(state):
	state["work_lights"] = not state["work_lights"]
	speak(state, "Work illumination activated" if  state["work_lights"] else "Work illumination deactivated")

def toggle_trailer(state):
	state["trailer_mode"] = not state["trailer_mode"]
	speak(state, "Trailer mode engaged" if state["trailer_mode"] else "Trailer mode disengaged")

def toggle_night_ops(state):
	state["night_ops"] = not state["night_ops"]

	if state["night_ops"]:
		state["light_bar"] = True
		state["work_lights"] = True
		state["cabin_lights"] = "AMBER"
		speak(state, "Night operations enabled")
	else:
		state["light_bar"] = False
		state["work_lights"] = False
		state["cabin_bar"] = "GREEN"
		speak(state, "Night opreations disabled")

def cycle_cabin_lights(state):
	options = ["GREEN", "AMBER", "RED", "OFF"]
	index = options.index(state["cabin_lights"])
	state["cabin_lights"] = options[(index + 1) % len(options)]
	speak(state, f"Cabin lights set to {state['cabin_lights'].lower()}")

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

