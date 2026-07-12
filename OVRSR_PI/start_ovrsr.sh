#!/bin/bash

cd "$HOME/OVRSR-OS" || exit 1

if [ -f ovrsr.env ]; then
	source ovrsr.env
fi

if [ "$OVRSR_AUTOSTART" != "1" ]; then
	echo "Overseer autostart disabled."
	exit 0
fi

source .venv/bin/activate
python dashboard.py
