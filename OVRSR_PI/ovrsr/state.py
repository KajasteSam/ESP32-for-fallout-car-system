def create_initial_state(audio_ready):
	return {
		"current_screen": "MAIN",
		"last_message": "WELCOME OVERSEER",
		"engine": "STANDBY",
		"light_bar": False,
		"work_lights": False,
		"cabin_lights": "GREEN",
		"trailer_mode": False,
		"night_ops": False,
		"voice": "NO MIC",
		"audio": "READY" if audio_ready else "NO DEVICE",
		"esp32": "NOT CONNECTED",
		"coolant": 72.0,
		"oil_temp": 68.0,
		"battery": 12.6,
		"rpm": 0,
		"gps_speed": 0,
	}
