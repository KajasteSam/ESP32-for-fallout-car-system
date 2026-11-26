import sqlite3
from datetime import datetime
from typing import Callable

from .odometer import (
	OdometerCorrection,
	OdometerReading,
	OdometerReadingInput,
	OdometerSequenceError,
	OdometerStore,
)
from .pygame_page import wrap_text


_PAGE_SIZE = 50


def format_odometer_summary(reading: OdometerReading) -> str:
	note = f" | {reading.note}" if reading.note else ""
	return (
		f"{reading.recorded_at} | {reading.mileage:,} {reading.unit} | "
		f"{reading.source}{note}"
	)


def draw_odometer_page(
	surface: object,
	fonts: object,
	readings: list[OdometerReading] | tuple[OdometerReading, ...],
	*,
	selected_index: int = 0,
	scroll_offset: int = 0,
	status_message: str = "",
	page_status: str = "",
	current_reading: OdometerReading | None = None,
) -> None:
	import pygame

	width, height = surface.get_size()
	if type(selected_index) is not int:
		raise TypeError("Selected reading index must be an integer.")
	if type(scroll_offset) is not int or scroll_offset < 0:
		raise ValueError("Scroll offset must be a non-negative integer.")
	selected = min(max(selected_index, 0), len(readings) - 1) if readings else -1
	latest = current_reading if current_reading is not None else (readings[-1] if readings else None)
	surface.fill((2, 8, 4))
	pygame.draw.rect(surface, (72, 255, 124), (24, 24, width - 48, height - 48), 2)
	surface.blit(
		fonts["title"].render("ODOMETER HISTORY", True, (72, 255, 124)),
		(48, 42),
	)
	current = (
		f"Current known mileage: {latest.mileage:,} {latest.unit}"
		if latest is not None
		else "Current known mileage: no accepted readings"
	)
	surface.blit(fonts["body"].render(current, True, (255, 190, 80)), (48, 92))
	surface.blit(
		fonts["small"].render(
			"UP/DOWN select  WHEEL scroll  PGUP older  PGDN newer  N new  C correct  H audit",
			True,
			(25, 120, 55),
		),
		(48, 128),
	)
	if page_status:
		surface.blit(
			fonts["small"].render(page_status, True, (255, 190, 80)),
			(48, 152),
		)
	top, bottom = 180, height - 100
	viewport_height = max(0, bottom - top)
	max_width = max(1, width - 96)
	lines = _reading_lines(readings, selected, fonts["body"], fonts["small"], max_width)
	content_height = sum(fonts[font_name].get_height() + 6 for _, font_name, _ in lines)
	effective_offset = min(scroll_offset, max(0, content_height - viewport_height))
	old_clip = surface.get_clip()
	surface.set_clip((24, top, width - 48, viewport_height))
	try:
		y = top - effective_offset
		for text, font_name, color in lines:
			font = fonts[font_name]
			line_height = font.get_height() + 6
			if y + line_height > top and y < bottom:
				surface.blit(font.render(text, True, color), (48, y))
			y += line_height
	finally:
		surface.set_clip(old_clip)
	if status_message:
		status_lines = wrap_text(status_message, fonts["small"], max_width)
		surface.blit(
			fonts["small"].render(status_lines[0], True, (255, 190, 80)),
			(48, height - 64),
		)
		if len(status_lines) > 1:
			surface.blit(
				fonts["small"].render(status_lines[1], True, (255, 190, 80)),
				(48, height - 40),
			)


def draw_odometer_audit_page(
	surface: object,
	fonts: object,
	reading: OdometerReading,
	corrections: list[OdometerCorrection] | tuple[OdometerCorrection, ...],
	*,
	scroll_offset: int = 0,
) -> None:
	import pygame

	width, height = surface.get_size()
	if type(scroll_offset) is not int or scroll_offset < 0:
		raise ValueError("Scroll offset must be a non-negative integer.")
	surface.fill((2, 8, 4))
	pygame.draw.rect(surface, (72, 255, 124), (24, 24, width - 48, height - 48), 2)
	surface.blit(
		fonts["title"].render("ODOMETER CORRECTION AUDIT", True, (72, 255, 124)),
		(48, 42),
	)
	surface.blit(
		fonts["small"].render("READ ONLY  WHEEL/PAGEUP/PAGEDOWN scroll  ESC back", True, (25, 120, 55)),
		(48, 92),
	)

	original_mileage = corrections[0].previous_mileage if corrections else reading.mileage
	entries = [
		(f"Reading ID: {reading.reading_id}", "body"),
		(f"Recorded at: {reading.recorded_at}", "body"),
		(f"Source: {reading.source}", "body"),
		(f"Original reading: {original_mileage:,} {reading.unit}", "body"),
		(f"Current effective reading: {reading.mileage:,} {reading.unit}", "body"),
	]
	if corrections:
		for correction in corrections:
			entries.extend(
				(
					(
						f"Correction ID {correction.correction_id}: "
						f"{correction.previous_mileage:,} -> {correction.corrected_mileage:,} {reading.unit}",
						"body",
					),
					(f"Corrected at: {correction.corrected_at}", "small"),
					(f"Reason: {correction.reason}", "small"),
				)
			)
	else:
		entries.append(("No corrections recorded.", "small"))

	left = 48
	top, bottom = 130, height - 90
	max_width = max(1, width - 96)
	lines = []
	for text, font_name in entries:
		font = fonts[font_name]
		lines.extend((line, font_name) for line in wrap_text(text, font, max_width))
	content_height = sum(fonts[name].get_height() + 6 for _, name in lines)
	viewport_height = max(0, bottom - top)
	effective_offset = min(scroll_offset, max(0, content_height - viewport_height))
	old_clip = surface.get_clip()
	surface.set_clip((24, top, width - 48, viewport_height))
	try:
		y = top - effective_offset
		for text, font_name in lines:
			font = fonts[font_name]
			line_height = font.get_height() + 6
			if y + line_height > top and y < bottom:
				surface.blit(font.render(text, True, (255, 190, 80)), (left, y))
			y += line_height
	finally:
		surface.set_clip(old_clip)


class OdometerHistoryUI:
	"""Standalone manual-entry and correction UI; persistence stays in OdometerStore."""

	def __init__(
		self,
		store: OdometerStore,
		*,
		now_provider: Callable[[], datetime] | None = None,
	):
		self._store = store
		self._now_provider = now_provider or (lambda: datetime.now().astimezone())
		self._readings: list[OdometerReading] = []
		self._current_reading: OdometerReading | None = None
		self._selected_index = 0
		self._scroll_offset = 0
		self._page_offset = 0
		self._has_older = False
		self._mode = "list"
		self._fields: dict[str, str] = {}
		self._active_field = 0
		self._dialog_scroll_offset = 0
		self._audit_scroll_offset = 0
		self._audit_reading: OdometerReading | None = None
		self._audit_corrections: list[OdometerCorrection] = []
		self._pending_correction: tuple[int, int, str] | None = None
		self.status_message = ""
		self.refresh()

	@property
	def readings(self) -> tuple[OdometerReading, ...]:
		return tuple(self._readings)

	@property
	def mode(self) -> str:
		return self._mode

	def refresh(self) -> None:
		while True:
			page = self._store.list_readings(
				limit=_PAGE_SIZE + 1,
				offset=self._page_offset,
				newest_first=True,
			)
			if page or self._page_offset == 0:
				break
			self._page_offset = max(0, self._page_offset - _PAGE_SIZE)
		self._has_older = len(page) > _PAGE_SIZE
		self._readings = page[:_PAGE_SIZE]
		self._current_reading = self._store.get_latest_reading()
		if self._readings:
			self._selected_index = max(0, min(self._selected_index, len(self._readings) - 1))
		else:
			self._selected_index = 0
		self._scroll_offset = 0

	def handle_event(self, event: object, pygame_module: object | None = None) -> None:
		pygame = pygame_module or _pygame()
		if self._mode == "audit":
			self._handle_audit_event(event, pygame)
		elif self._mode == "confirm_correction":
			self._handle_correction_confirmation(event, pygame)
		elif self._mode in ("new_reading", "correct_reading"):
			self._handle_form_event(event, pygame)
		else:
			self._handle_list_event(event, pygame)

	def draw(self, surface: object, fonts: object) -> None:
		if self._mode == "audit" and self._audit_reading is not None:
			draw_odometer_audit_page(
				surface,
				fonts,
				self._audit_reading,
				self._audit_corrections,
				scroll_offset=self._audit_scroll_offset,
			)
			return
		draw_odometer_page(
			surface,
			fonts,
			self._readings,
			selected_index=self._selected_index,
			scroll_offset=self._scroll_offset,
			status_message=self.status_message,
			page_status=self._page_status(),
			current_reading=self._current_reading,
		)
		if self._mode in ("new_reading", "correct_reading"):
			self._draw_form(surface, fonts)
		elif self._mode == "confirm_correction":
			self._draw_confirmation(surface, fonts)

	def _handle_list_event(self, event: object, pygame: object) -> None:
		if event.type == pygame.MOUSEWHEEL:
			self._scroll_offset = max(0, self._scroll_offset - event.y * 40)
			return
		if event.type != pygame.KEYDOWN:
			return
		if event.key == pygame.K_PAGEUP:
			if self._has_older:
				self._page_offset += _PAGE_SIZE
				self._selected_index = 0
				self.refresh()
		elif event.key == pygame.K_PAGEDOWN:
			if self._page_offset > 0:
				self._page_offset = max(0, self._page_offset - _PAGE_SIZE)
				self._selected_index = 0
				self.refresh()
		elif event.key == pygame.K_h:
			self._open_audit()
		elif event.key == pygame.K_UP:
			self._selected_index = max(0, self._selected_index - 1)
		elif event.key == pygame.K_DOWN:
			self._selected_index = (
				max(0, min(self._selected_index + 1, len(self._readings) - 1))
				if self._readings
				else 0
			)
		elif event.key == pygame.K_n:
			self._open_new_form()
		elif event.key == pygame.K_c:
			self._open_correction_form()

	def _open_audit(self) -> None:
		reading = self._selected_reading()
		if reading is None:
			self.status_message = "Select an odometer reading to inspect its audit history."
			return
		try:
			current = self._store.get_reading(reading.reading_id)
			if current is None:
				self.status_message = "The selected odometer reading no longer exists."
				self.refresh()
				return
			self._audit_corrections = self._store.list_corrections(reading.reading_id)
			self._audit_reading = current
			self._audit_scroll_offset = 0
			self._mode = "audit"
		except (OdometerReadingNotFoundError, sqlite3.Error) as error:
			self.status_message = str(error)

	def _handle_audit_event(self, event: object, pygame: object) -> None:
		if event.type == pygame.MOUSEWHEEL:
			self._audit_scroll_offset = max(0, self._audit_scroll_offset - event.y * 40)
			return
		if event.type != pygame.KEYDOWN:
			return
		if event.key == pygame.K_PAGEUP:
			self._audit_scroll_offset = max(0, self._audit_scroll_offset - 160)
		elif event.key == pygame.K_PAGEDOWN:
			self._audit_scroll_offset += 160
		elif event.key == pygame.K_ESCAPE:
			self._audit_reading = None
			self._audit_corrections = []
			self._mode = "list"

	def _page_status(self) -> str:
		if self._page_offset == 0:
			return "Newest readings" + (" | Page Up: older history" if self._has_older else "")
		return "Older history | Page Down: newer" + (
			" | Page Up: more older" if self._has_older else ""
		)

	def _open_new_form(self) -> None:
		self._dialog_scroll_offset = 0
		self._fields = {
			"recorded_at": self._now_provider().isoformat(),
			"mileage": "",
			"note": "",
		}
		self._active_field = 0
		self._mode = "new_reading"
		self.status_message = "Tab changes field; Enter saves a manual reading."
		_toggle_text_input(True)

	def _open_correction_form(self) -> None:
		if not self._readings:
			self.status_message = "There is no reading to correct."
			return
		reading = self._readings[self._selected_index]
		self._dialog_scroll_offset = 0
		self._pending_correction = None
		self._fields = {
			"mileage": str(reading.mileage),
			"reason": "",
		}
		self._active_field = 0
		self._mode = "correct_reading"
		self.status_message = "Enter corrected km and reason; Enter reviews the correction."
		_toggle_text_input(True)

	def _handle_form_event(self, event: object, pygame: object) -> None:
		if event.type == pygame.MOUSEWHEEL:
			self._dialog_scroll_offset = max(0, self._dialog_scroll_offset - event.y * 40)
			return
		if event.type == pygame.TEXTINPUT:
			name = _form_fields(self._mode)[self._active_field]
			value = self._fields[name]
			maximum = 2000 if name in ("note", "reason") else 64
			if len(value) + len(event.text) <= maximum:
				self._fields[name] = value + event.text
			return
		if event.type != pygame.KEYDOWN:
			return
		if event.key == pygame.K_PAGEUP:
			self._dialog_scroll_offset = max(0, self._dialog_scroll_offset - 160)
			return
		if event.key == pygame.K_PAGEDOWN:
			self._dialog_scroll_offset += 160
			return
		if event.key == pygame.K_ESCAPE:
			self._close_form()
		elif event.key == pygame.K_TAB:
			self._active_field = (self._active_field + 1) % len(_form_fields(self._mode))
		elif event.key == pygame.K_BACKSPACE:
			name = _form_fields(self._mode)[self._active_field]
			self._fields[name] = self._fields[name][:-1]
		elif event.key == pygame.K_RETURN:
			if self._mode == "new_reading":
				self._save_new_reading()
			else:
				self._prepare_correction()

	def _save_new_reading(self) -> None:
		try:
			mileage = int(self._fields["mileage"].strip())
			reading = OdometerReadingInput(
				recorded_at=self._fields["recorded_at"],
				mileage=mileage,
				source="manual",
				note=self._fields["note"],
			)
			self._store.add_reading(reading)
			self._page_offset = 0
			self.refresh()
			self.status_message = "Manual odometer reading saved."
			self._close_form()
		except (TypeError, ValueError, OdometerSequenceError, sqlite3.Error) as error:
			self.status_message = str(error)

	def _prepare_correction(self) -> None:
		try:
			reading = self._selected_reading()
			if reading is None:
				raise ValueError("Select an odometer reading to correct.")
			mileage = int(self._fields["mileage"].strip())
			reason = self._fields["reason"].strip()
			if not reason:
				raise ValueError("A correction reason is required.")
			if mileage < 0:
				raise ValueError("Mileage must be a non-negative integer.")
			if mileage == reading.mileage:
				raise ValueError("Corrected mileage must differ from the current reading.")
			self._pending_correction = (reading.reading_id, mileage, reason)
			self._mode = "confirm_correction"
			self.status_message = "Review the correction, then press Y to apply or N to cancel."
		except (TypeError, ValueError) as error:
			self.status_message = str(error)

	def _handle_correction_confirmation(self, event: object, pygame: object) -> None:
		if event.type != pygame.KEYDOWN:
			return
		if event.key in (pygame.K_n, pygame.K_ESCAPE):
			self._pending_correction = None
			self._close_form()
			self.status_message = "Correction cancelled."
			return
		if event.key not in (pygame.K_y, pygame.K_RETURN):
			return
		pending = self._pending_correction
		if pending is None:
			self._close_form()
			self.status_message = "No correction is awaiting confirmation."
			return
		try:
			self._store.correct_reading(pending[0], pending[1], pending[2])
			self.refresh()
			self.status_message = "Odometer reading corrected; prior value retained in history."
		except (TypeError, ValueError, OdometerSequenceError, sqlite3.Error) as error:
			self.status_message = str(error)
		finally:
			self._pending_correction = None
			self._close_form()

	def _close_form(self) -> None:
		_toggle_text_input(False)
		self._fields = {}
		self._pending_correction = None
		self._mode = "list"

	def _selected_reading(self) -> OdometerReading | None:
		if not self._readings:
			return None
		return self._readings[self._selected_index]

	def _draw_form(self, surface: object, fonts: object) -> None:
		is_new = self._mode == "new_reading"
		_draw_overlay(surface, fonts, "ADD MANUAL ODOMETER READING" if is_new else "CORRECT ODOMETER READING")
		fields = _form_fields(self._mode)
		labels = {
			"recorded_at": "Date/time (ISO-8601 with timezone)",
			"mileage": "Mileage in km" if is_new else "Corrected mileage in km",
			"note": "Optional note",
			"reason": "Correction reason",
		}
		lines = []
		for index, name in enumerate(fields):
			marker = ">" if index == self._active_field else " "
			color = (255, 190, 80) if index == self._active_field else (72, 255, 124)
			lines.append(
				(f"{marker} {labels[name]}: {self._fields.get(name, '')}", "small", color)
			)
		_draw_scrollable_dialog(
			surface,
			fonts,
			lines,
			self._dialog_scroll_offset,
			"Text input; Tab changes field; Enter continues; Escape cancels.",
		)

	def _draw_confirmation(self, surface: object, fonts: object) -> None:
		_draw_overlay(surface, fonts, "CONFIRM ODOMETER CORRECTION")
		pending = self._pending_correction
		reading = self._selected_reading()
		lines = []
		if pending is not None and reading is not None:
			lines.extend(
				(
					(f"Reading ID: {pending[0]}", "small", (255, 190, 80)),
					(f"Recorded at: {reading.recorded_at}", "small", (255, 190, 80)),
					(f"Source: {reading.source}", "small", (255, 190, 80)),
					(
						f"Mileage: {reading.mileage:,} km -> {pending[1]:,} km",
						"small",
						(255, 190, 80),
					),
					(f"Reason: {pending[2]}", "small", (255, 190, 80)),
				)
			)
		_draw_scrollable_dialog(
			surface,
			fonts,
			lines,
			self._dialog_scroll_offset,
			"Press Y to apply or N/Escape to cancel.",
		)


def _reading_lines(
	readings: list[OdometerReading] | tuple[OdometerReading, ...],
	selected: int,
	body_font: object,
	small_font: object,
	max_width: int,
) -> list[tuple[str, str, tuple[int, int, int]]]:
	lines: list[tuple[str, str, tuple[int, int, int]]] = []
	for index, reading in enumerate(readings):
		color = (255, 190, 80) if index == selected else (72, 255, 124)
		header = f"{reading.recorded_at} | {reading.mileage:,} {reading.unit} | {reading.source}"
		lines.extend((line, "body", color) for line in wrap_text(header, body_font, max_width))
		if reading.note:
			lines.extend(
				(line, "small", (25, 120, 55))
				for line in wrap_text(f"Note: {reading.note}", small_font, max_width)
			)
		lines.append(("", "small", (25, 120, 55)))
	return lines


def _form_fields(mode: str) -> tuple[str, ...]:
	return ("recorded_at", "mileage", "note") if mode == "new_reading" else ("mileage", "reason")


def _draw_overlay(surface: object, fonts: object, title: str) -> None:
	pygame = _pygame()
	width, height = surface.get_size()
	rect = (width // 10, height // 5, width * 4 // 5, height * 3 // 5)
	pygame.draw.rect(surface, (2, 8, 4), rect)
	pygame.draw.rect(surface, (255, 190, 80), rect, 2)
	_draw_line(surface, fonts, title, rect[1] + 30, large=True)


def _draw_line(
	surface: object,
	fonts: object,
	text: str,
	y: int,
	*,
	large: bool = False,
) -> None:
	font = fonts["title"] if large else fonts["small"]
	surface.blit(font.render(text, True, (255, 190, 80)), (100, y))


def _draw_scrollable_dialog(
	surface: object,
	fonts: object,
	entries: list[tuple[str, str, tuple[int, int, int]]],
	scroll_offset: int,
	footer: str,
) -> None:
	width, height = surface.get_size()
	left = width // 10 + 24
	top = height // 5 + 72
	bottom = height * 4 // 5 - 42
	max_width = max(1, width - 2 * left)
	wrapped = []
	for text, font_name, color in entries:
		font = fonts[font_name]
		wrapped.extend((line, font_name, color) for line in wrap_text(text, font, max_width))
	content_height = sum(fonts[name].get_height() + 4 for _, name, _ in wrapped)
	viewport_height = max(0, bottom - top)
	effective_offset = min(scroll_offset, max(0, content_height - viewport_height))
	old_clip = surface.get_clip()
	surface.set_clip((left, top, max_width, viewport_height))
	try:
		y = top - effective_offset
		for text, font_name, color in wrapped:
			font = fonts[font_name]
			line_height = font.get_height() + 4
			if y + line_height > top and y < bottom:
				surface.blit(font.render(text, True, color), (left, y))
			y += line_height
	finally:
		surface.set_clip(old_clip)
	_draw_line(surface, fonts, footer, bottom + 8)


def _toggle_text_input(start: bool) -> None:
	try:
		pygame = _pygame()
	except ImportError:
		return
	key = getattr(pygame, "key", None)
	method = getattr(key, "start_text_input" if start else "stop_text_input", None)
	if callable(method):
		method()


def _pygame() -> object:
	import pygame

	return pygame
