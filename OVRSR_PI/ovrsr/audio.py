import subprocess

def speak(state, text):
	state["last_message"] = text
	print("Overseer:", text)

	try:
		subprocess.Popen(["espeak-ng", text])
	except FileNotFoundError:
		print("espeak-ng not installed")
