import pygame
import time

from ovrsr.audio import speak
from ovrsr.controls import handle_key
from ovrsr.simulation import update_simulation
from ovrsr.state import create_initial_state
from ovrsr.ui import WIDTH, HEIGHT, create_fonts, boot_screen, draw_dashboard

pygame.init()
production = False
audio_ready = False

try:
	pygame.mixer.init()
	audio_ready = True
except pygame.error:
	audio_ready = False

screen = pygame.display.set_mode((WIDTH, HEIGHT), pygame.FULLSCREEN)
pygame.display.set_caption("ROBCO OPERATING SYSTEM")

clock = pygame.time.Clock()
fonts = create_fonts()
state = create_initial_state(audio_ready)
start_time = time.time()
if production:
	boot_screen(screen, fonts, state)
speak(state, "Welcome back Overseer")

while True:
	elapsed = time.time() - start_time
	update_simulation(state, elapsed)

	for event in pygame.event.get():
		if event.type == pygame.QUIT:
			pygame.quit()
			raise SystemExit

		if event.type == pygame.KEYDOWN:
			handle_key(event.key, state)

	draw_dashboard(screen, fonts,state)
	pygame.display.flip()
	clock.tick(30)
