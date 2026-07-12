import random
import math

def update_simulation(state, elapsed):
	if state["engine"] == "RUNNING":
		state["rpm"] = int(850 + math.sin(elapsed * 1.8) * 80 + random.randint(-20,20))
		state["coolant"] += random.uniform(-0.03, 0.08)
		state["oil_temp"] += random.uniform(-0.02, 0.06)
		state["battery"] = 13.8 + math.sin(elapsed * 0.5) * 0.1
	else:
		state["rpm"] = 0
		state["coolant"] += random.uniform(-0.04, 0.01)
		state["oil_temp"] += random.uniform(-0.04, 0.01)
		state["battery"] += random.uniform(-0.003, 0.001)

	state["coolant"] = max(20.0, min(110.0, state["coolant"]))
	state["oil_temp"] = max(20.0, min(125.0, state["oil_temp"]))
	state["battery"] = max(11,4, min(14.4, state["battery"]))
