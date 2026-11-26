
import pygame
import time
import random

#ui scale
WIDTH,HEIGHT = 1024, 768

#ui colors
GREEN = (72, 255, 124)
DIM_GREEN = (25, 120, 55)
DARK = (2, 8, 4)
BLACK = (0, 0, 0)
RED = (255, 80, 70)
AMBER = (255, 190, 80)

#ui fonts
def create_fonts():
	return {
		"big" : pygame.font.SysFont("monospace", 64, bold=True),
		"med" : pygame.font.SysFont("monospace", 24, bold=True),
		"small" : pygame.font.SysFont("monospace", 19),
		"tiny" : pygame.font.SysFont("monospace", 16),
	}


def draw_text(screen, text, font, color, x , y):
	surface = font.render(text, True, color)
	screen.blit(surface, (x,y))

def draw_box(screen, fonts, theme, x, y, w, h, title=None):
	pygame.draw.rect(screen, theme["dim"], (x, y, w, h), 2)
	if title:
		draw_text(screen, title, fonts["small"], theme["main"], x + 16, y + 12)

def draw_scanlines(screen, theme):
	for y in range(0, HEIGHT, 4):
		pygame.draw.line(screen, theme["scanline"], (0, y), (WIDTH, y))

def draw_noise(screen, theme):
	for _ in range(60):
		x = random.randint(0, WIDTH -1 )
		y = random.randint( 0, HEIGHT - 1)
		screen.set_at((x, y), theme["dim"])

def bool_text(value):
	return "ON" if value else "OFF"

def warning_color(label, value, theme):
	if label == "COOLANT" and value >= 95:
		return RED
	if label == "OIL_TEMP" and value >= 110:
		return RED
	if label == "BATTERY" and value < 12.0:
		return RED
	if label == "BATTERY" and value < 12.3:
		return AMBER
	return theme["main"]

def draw_header(screen, fonts, state, theme):
	pygame.draw.rect(screen, theme["main"], (40, 40, WIDTH - 80, HEIGHT - 80), 2)
	pygame.draw.rect(screen, theme["dim"], (58, 57, WIDTH - 116, HEIGHT - 116), 1)
	draw_text(screen, "ROBCO OPERATING SYSTEM", fonts["big"], theme["main"], 80, 68)
	draw_text(screen, "VAULT-TEC Fusion Flea / REPAIR MODE", fonts["med"], theme["main"], 86, 143)

	draw_text(screen, f"SCREEN: {state['current_screen']}", fonts["small"], theme["main"], 720, 174)
	draw_text(screen, "M - MAIN L - LIGHTS D - DIAG G - SETTINGS", fonts["tiny"], theme["dim"], 86, 174)

def draw_footer(screen, fonts, state, theme):
	draw_text(screen, "LAST MESSAGE:" + state["last_message"], fonts["med"], theme["main"], 90, HEIGHT - 135)
	draw_text(screen, "ESC - EXIT", fonts["tiny"], theme["dim"], 90, HEIGHT - 105)

def draw_main_screen(screen, fonts, state, theme):
	draw_box(screen, fonts, theme, 80, 210, 500, 330, "Fusion Flea Status")

	readings =[
		("ENGINE", state["engine"]),
		("RPM", f"{state['rpm']}"),
		("COOLANT", f"{state['coolant']:.1f} C"),
		("OIL TEMP", f"{state['oil_temp']:.1f} C " ),
		("GPS SPEED", f"{state['gps_speed']} KM/H"),
	]

	y = 260
	for label, value in readings:
		raw_value = 0
		if label == "COOLANT":
			raw_value = state["coolant"]
		elif label == "OIL TEMP":
			raw_value = state["oil_temp"]
		if label == "BATTERY":
			raw_value = state["battery"]

		color = warning_color(label, raw_value, theme)
		draw_text(screen, f"{label:<12}", fonts["med"], theme["main"], 115, y)
		draw_text(screen, f"{value:>14}", fonts["med"], color, 330, y)
		y += 42

	draw_box(screen, fonts, theme, 620, 210, 320, 330, "QUICK COMMANDS")

	commands = [
		"S - SHOW STATUS",
		"E - ENGINE IGNITION",
		"L - LIGHT BAR SWITCH",
		"T - TRAILER ENGAGE",
		"N - NIGHT OPERATIONS",
	]

	y = 270
	for command in commands:
		draw_text(screen, command, fonts["small"], theme["main"], 650, y)
		y += 42

def draw_lighting_screen(screen, fonts, state, theme):
	draw_box(screen, fonts, theme, 80, 210, 500, 330, "LIGHTING CONTROL")

	items = [
		("LIGHT BAR", bool_text(state["light_bar"])),
		("WORK LIGHTS", bool_text(state["work_lights"])),
		("CABIN LIGHTS", state["cabin_lights"]),
		("NIGHT OPERATIONS", bool_text(state["night_ops"])),
		("TRAILER ENGAGE", bool_text(state["trailer_mode"])),
	]

	y = 270
	for label, value in items:
		color = theme["main"] if value != "OFF" else theme["dim"]
		draw_text(screen, f"{label:<14}", fonts["med"], theme["main"], 120, y)
		draw_text(screen, f"{value:>10}", fonts["med"], color, 350, y)
		y += 48

	draw_box(screen, fonts, theme, 620, 210, 320, 330, "KEYS") 

	keys = [
		"L - TOGGLE LIGHT BAR",
		"W - TOGGLE WORK LIGHTS",
		"C - CABIN COLOR",
		"N - NIGHT OPERATIONS SWITCH",
		"T - TRAILER ENGAGE",
	]

	y = 270
	for key in keys:
		draw_text(screen, key, fonts["small"], theme["main"],650, y)
		y += 42

def draw_diagnostics_screen(screen, fonts, state, theme):
	draw_box(screen, fonts, theme, 80, 210, 860, 330, "DIAGNOSTICS") 

	diagnostics = [
		("DISPLAY", "ONLINE"),
		("AUDIO", state["audio"]),
		("VOICE INPUT", state["voice"]),
		("ESP32 LINK", state["esp32"]),
		("SENSOR STATUS", "DISABLED"),
		("AUTOSTART", "DISABLED"),
		("POWER", "CHECK WARNING ICONS"),
	]

	y = 270
	for label, value in diagnostics:
		color = theme["main"]

		if value in ["NO DEVICE", "NO MIC","NOT CONNECTED", "CHECK WARNING ICONS"]:
			color = AMBER
		elif value == "DISABLED":
			color = RED

		draw_text(screen, f"{label:<16}", fonts["med"], theme["main"], 130, y)
		draw_text(screen, value, fonts["med"], color, 500, y)
		y += 38

def draw_settings_screen(screen, fonts, state, theme):
	draw_box(screen, fonts, theme, 80,210, 860, 330, "SETTINGS")

	settings = [
		"This screen is in developement",
		"later this can control audio, brightness",
		"theme profile, startup behaviour and esp32 port",
		"",
		"for now settings live somewhere else(ovrsr.env.",
		"So scram!",
	]

	y = 270
	for line in settings:
		if line == "So scram!":
			draw_text(screen, line, fonts["med"], RED,130, y)
		else:
			draw_text(screen, line, fonts["small"], theme["main"],130, y)
		y += 38

def draw_current_screen(screen, fonts, state, theme):
	if state["current_screen"] == "MAIN":
		draw_main_screen(screen,fonts,state,theme)
	elif state["current_screen"] == "LIGHTING":
		draw_lighting_screen(screen,fonts,state,theme)
	elif state["current_screen"] == "DIAGNOSTICS":
		draw_diagnostics_screen(screen,fonts,state,theme)
	elif state["current_screen"] == "SETTINGS":
		draw_settings_screen(screen,fonts,state,theme)

def theme_colors(state):
	mode = state.get("cabin_lights", "GREEN").upper()

	if mode == "AMBER":
		return {
			"main": (255, 190, 80),
			"dim": (120, 80, 25),
			"dark": (10, 6, 2),
			"scanline": (18, 11, 2),
	}

	if mode == "RED":
		return  {
			"main": (255, 80, 70),
			"dim": (120, 35, 30),
			"dark": (10, 2, 2),
			"scanline": (18, 2, 2),
	}

	if mode == "OFF":
		return  {
			"main": (120, 120, 120),
			"dim": (55 ,55 , 55),
			"dark": (4, 4, 4),
			"scanline": (12, 12, 12),
	}

	return {
		"main": GREEN,
		"dim": DIM_GREEN,
		"dark": DARK,
		"scanline": (0, 18, 6),
	}

def draw_dashboard(screen, fonts, state):
	theme = theme_colors(state)
	screen.fill(theme["dark"])
	draw_header(screen, fonts, state, theme)
	draw_current_screen(screen, fonts, state, theme)
	draw_footer(screen, fonts, state, theme)
	draw_scanlines(screen, theme)
	draw_noise(screen, theme)

def boot_status_color(label, status, theme):
	if label == "SENSORS" and status == "DISABLED":
		return AMBER

	if label in ["AUDIO","VOICE","ESP32"] and status != "ONLINE":
		return RED

	if status == "ONLINE":
		return theme["main"]


def draw_boot_line(screen, fonts, label, status, x, y, dot_count, theme, show_status=True):
	dots = "." * dot_count
	label_text = f"{label:<8}"

	draw_text(screen, label_text, fonts["med"], theme["main"], x, y)
	draw_text(screen, dots, fonts["med"], theme["dim"], x + 210, y)

	if show_status:
		draw_text(screen, status, fonts["med"], boot_status_color(label, status, theme), x + 430,y)

def boot_screen(screen, fonts, state):
	theme = theme_colors(state)
	boot_items= [
		("DISPLAY","ONLINE"),
		("AUDIO", state["audio"]),
		("VOICE", state["voice"]),
		("ESP32", state["esp32"]),
		("SENSORS","DISABLED"),
	]

	screen.fill(theme["dark"])
	draw_scanlines(screen, theme)
	draw_text(screen, "ROBCO INDUSTRIES", fonts["med"], theme["main"], 120, 100)
	pygame.display.flip()
	time.sleep(0.8)

	#blinking dots for initializing
	for _ in range(2):
		for dot_count in range(1,4):
			screen.fill(theme["dark"])
			draw_scanlines(screen, theme)
			#redraw title
			draw_text(screen, "ROBCO INDUSTRIES", fonts["med"], theme["main"], 120, 100)
			draw_text(
				screen,
				"VAULT-TEC INITIALIZING" + "." *dot_count,
				fonts["med"],
				theme["main"],
				120,
				150,
			)

			pygame.display.flip()
			time.sleep(0.45)

	finished_items = []

	for label, status in boot_items:
		for dot_count in range(1,9):
			screen.fill(theme["dark"])
			draw_scanlines(screen, theme)

			draw_text(screen, "ROBCO INDUSTRIES", fonts["med"], theme["main"], 120, 100)
			draw_text(screen, "VAULT-TEC INITIALIZING...", fonts["med"], theme["main"], 120, 150)

			y = 230

			for finished_label, finished_status in finished_items:
				draw_boot_line(screen, fonts, finished_label, finished_status, 120, y, 8, theme)
				y += 48

			draw_boot_line(screen, fonts, label, status,120, y, dot_count, theme, dot_count == 9)

			pygame.display.flip()
			time.sleep(0.18)

		finished_items.append((label,status))
		time.sleep(0.25)

	screen.fill(theme["dark"])
	draw_scanlines(screen, theme)


	draw_text(screen, "ROBCO INDUSTRIES", fonts["med"], theme["main"], 120, 100)
	draw_text(screen, "VAULT-TEC INITIALIZING...", fonts["med"], theme["main"], 120, 150)

	y = 230
	for label, status in finished_items:
		draw_boot_line(screen, fonts, label, status, 120, y, 8, theme)
		y += 48

	draw_text(screen, "WELCOME OVERSEER!", fonts["big"], theme["main"], 120, 560)

	pygame.display.flip()
	time.sleep(1.2)
