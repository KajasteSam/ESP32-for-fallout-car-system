import sqlite3
from datetime import datetime
from typing import Callable

from .models import MaintenanceRecord, MaintenanceRecordInput
from .pygame_page import draw_maintenance_page
from .store import (
	ConfirmationRequiredError,
	MaintenanceStore,
	RecordNotFoundError,
)
from .pygame_page import wrap_text


_PAGE_SIZE = 50
_FIELD_NAMES = (
	"service_date",
	"mileage",
	"maintenance_type",
	"description",
	"parts_used",
	"notes",
)
_FIELD_LABELS = {
	"service_date": "Date or date/time (ISO-8601; timed values need a timezone)",
	"mileage": "Mileage in km (optional)",
	"maintenance_type": "Maintenance type",
	"description": "Description",
	"parts_used": "Parts used (comma-separated)",
	"notes": "Notes (optional)",
}
_FIELD_LIMITS = {
	"service_date": 64,
	"mileage": 20,
	"maintenance_type": 100,
	"description": 2000,
	"parts_used": 1000,
	"notes": 5000,
}


class MaintenanceHistoryUI:
	"""Standalone Pygame event/controller layer that calls MaintenanceStore methods."""

	def __init__(
		self,
		store: MaintenanceStore,
		*,
		now_provider: Callable[[], datetime] | None = None,
	):
		self._store = store
		self._now_provider = now_provider or (lambda: datetime.now().astimezone())
		self._records: list[MaintenanceRecord] = []
		self._selected_index = 0
		self._scroll_offset = 0
		self._page_offset = 0
		self._has_older = False
		self._mode = "list"
		self._fields: dict[str, str] = {}
		self._active_field = 0
		self._dialog_scroll_offset = 0
		self._editing_record_id: int | None = None
		self._pending_delete: MaintenanceRecord | None = None
		self.status_message = ""
		self.refresh()

	@property
	def records(self) -> tuple[MaintenanceRecord, ...]:
		return tuple(self._records)

	@property
	def mode(self) -> str:
		return self._mode

	def refresh(self) -> None:
		while True:
			page = self._store.list_records(
				limit=_PAGE_SIZE + 1,
				offset=self._page_offset,
				newest_first=True,
			)
			if page or self._page_offset == 0:
				break
			self._page_offset = max(0, self._page_offset - _PAGE_SIZE)
		self._has_older = len(page) > _PAGE_SIZE
		self._records = page[:_PAGE_SIZE]
		if self._records:
			self._selected_index = max(0, min(self._selected_index, len(self._records) - 1))
		else:
			self._selected_index = 0
		self._scroll_offset = 0

	def handle_event(self, event: object, pygame_module: object | None = None) -> None:
		pygame = pygame_module or _pygame()
		if self._mode == "confirm_delete":
			self._handle_delete_confirmation(event, pygame)
		elif self._mode == "form":
			self._handle_form_event(event, pygame)
		else:
			self._handle_list_event(event, pygame)

	def draw(self, surface: object, fonts: object) -> None:
		draw_maintenance_page(
			surface,
			fonts,
			self._records,
			selected_index=self._selected_index,
			scroll_offset=self._scroll_offset,
			status_message=self.status_message,
			page_status=self._page_status(),
		)
		if self._mode == "form":
			self._draw_form(surface, fonts)
		elif self._mode == "confirm_delete":
			self._draw_delete_confirmation(surface, fonts)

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
		elif event.key == pygame.K_UP:
			self._selected_index = max(0, self._selected_index - 1)
		elif event.key == pygame.K_DOWN:
			self._selected_index = min(len(self._records) - 1, self._selected_index + 1)
		elif event.key == pygame.K_n:
			self._open_form()
		elif event.key == pygame.K_e:
			self._open_edit_form()
		elif event.key == pygame.K_d:
			self._request_delete()

	def _open_form(self, record: MaintenanceRecord | None = None) -> None:
		self._dialog_scroll_offset = 0
		self._editing_record_id = record.record_id if record else None
		self._fields = {
			"service_date": (
				record.service_date
				if record is not None
				else self._now_provider().isoformat()
			),
			"mileage": "" if record is None or record.mileage is None else str(record.mileage),
			"maintenance_type": record.maintenance_type if record else "",
			"description": record.description if record else "",
			"parts_used": ", ".join(record.parts_used) if record else "",
			"notes": record.notes if record else "",
		}
		self._active_field = 0
		self._mode = "form"
		self.status_message = "Tab changes field; Enter saves; Escape cancels."
		_toggle_text_input(True)

	def _open_edit_form(self) -> None:
		record = self._selected_record()
		if record is None:
			self.status_message = "Select a maintenance record to edit."
			return
		self._open_form(record)

	def _request_delete(self) -> None:
		record = self._selected_record()
		if record is None:
			self.status_message = "Select a maintenance record to delete."
			return
		self._pending_delete = record
		self._dialog_scroll_offset = 0
		self._mode = "confirm_delete"
		self.status_message = "Review the record, then press Y to delete or N to cancel."

	def _handle_delete_confirmation(self, event: object, pygame: object) -> None:
		if event.type == pygame.MOUSEWHEEL:
			self._dialog_scroll_offset = max(0, self._dialog_scroll_offset - event.y * 40)
			return
		if event.type != pygame.KEYDOWN:
			return
		if event.key == pygame.K_PAGEUP:
			self._dialog_scroll_offset = max(0, self._dialog_scroll_offset - 160)
			return
		if event.key == pygame.K_PAGEDOWN:
			self._dialog_scroll_offset += 160
			return
		if event.key in (pygame.K_n, pygame.K_ESCAPE):
			self._pending_delete = None
			self._mode = "list"
			self.status_message = "Deletion cancelled."
			return
		if event.key not in (pygame.K_y, pygame.K_RETURN):
			return
		record = self._pending_delete
		if record is None:
			self._mode = "list"
			self.status_message = "No record is awaiting confirmation."
			return
		try:
			self._store.delete_record(
				record.record_id,
				confirmer=_EventDeletionConfirmation(record),
			)
			self._page_offset = 0
			self.refresh()
			self.status_message = "Maintenance record deleted."
		except (ConfirmationRequiredError, RecordNotFoundError, sqlite3.Error) as error:
			self.status_message = str(error)
		finally:
			self._pending_delete = None
			self._mode = "list"

	def _handle_form_event(self, event: object, pygame: object) -> None:
		if event.type == pygame.MOUSEWHEEL:
			self._dialog_scroll_offset = max(0, self._dialog_scroll_offset - event.y * 40)
			return
		if event.type == pygame.TEXTINPUT:
			name = _FIELD_NAMES[self._active_field]
			value = self._fields[name]
			text = event.text
			limit = _FIELD_LIMITS[name]
			if len(value) + len(text) <= limit:
				self._fields[name] = value + text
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
			self._active_field = (self._active_field + 1) % len(_FIELD_NAMES)
		elif event.key == pygame.K_BACKSPACE:
			name = _FIELD_NAMES[self._active_field]
			self._fields[name] = self._fields[name][:-1]
		elif event.key == pygame.K_RETURN:
			self._save_form()

	def _save_form(self) -> None:
		try:
			mileage_text = self._fields["mileage"].strip()
			mileage = int(mileage_text) if mileage_text else None
			parts = tuple(
				part.strip()
				for part in self._fields["parts_used"].split(",")
				if part.strip()
			)
			record = MaintenanceRecordInput(
				service_date=self._fields["service_date"],
				mileage=mileage,
				maintenance_type=self._fields["maintenance_type"],
				description=self._fields["description"],
				parts_used=parts,
				notes=self._fields["notes"],
			)
			if self._editing_record_id is None:
				self._store.create_record(record)
				self.status_message = "Maintenance record created."
			else:
				self._store.update_record(self._editing_record_id, record)
				self.status_message = "Maintenance record updated."
			self._page_offset = 0
			self.refresh()
			self._close_form()
		except (TypeError, ValueError, RecordNotFoundError, sqlite3.Error) as error:
			self.status_message = str(error)

	def _close_form(self) -> None:
		_toggle_text_input(False)
		self._fields = {}
		self._editing_record_id = None
		self._mode = "list"

	def _selected_record(self) -> MaintenanceRecord | None:
		if not self._records:
			return None
		return self._records[self._selected_index]

	def _draw_form(self, surface: object, fonts: object) -> None:
		_draw_overlay(surface, fonts, "EDIT MAINTENANCE" if self._editing_record_id else "NEW MAINTENANCE")
		lines = []
		for index, name in enumerate(_FIELD_NAMES):
			marker = ">" if index == self._active_field else " "
			value = self._fields.get(name, "")
			color = (255, 190, 80) if index == self._active_field else (72, 255, 124)
			lines.append((f"{marker} {_FIELD_LABELS[name]}: {value}", "small", color))
		_draw_scrollable_dialog(
			surface,
			fonts,
			lines,
			self._dialog_scroll_offset,
			"Text input; Tab changes field; Enter saves; Escape cancels.",
		)

	def _draw_delete_confirmation(self, surface: object, fonts: object) -> None:
		_draw_overlay(surface, fonts, "CONFIRM MAINTENANCE DELETION")
		record = self._pending_delete
		lines = []
		if record is not None:
			mileage = f"{record.mileage:,} km" if record.mileage is not None else "not recorded"
			lines.extend(
				(
					(f"Record ID: {record.record_id}", "small", (255, 190, 80)),
					(f"Date/time: {record.service_date}", "small", (255, 190, 80)),
					(f"Mileage: {mileage}", "small", (255, 190, 80)),
					(f"Type: {record.maintenance_type}", "small", (255, 190, 80)),
					(f"Description: {record.description}", "small", (255, 190, 80)),
					(
						f"Parts: {', '.join(record.parts_used) if record.parts_used else 'none recorded'}",
						"small",
						(255, 190, 80),
					),
					(f"Notes: {record.notes or 'none'}", "small", (255, 190, 80)),
				)
			)
		_draw_scrollable_dialog(
			surface,
			fonts,
			lines,
			self._dialog_scroll_offset,
			"Press Y to delete or N/Escape to cancel.",
		)

	def _page_status(self) -> str:
		if self._page_offset == 0:
			return "Newest records" + (" | Page Up: older history" if self._has_older else "")
		return "Older history | Page Down: newer" + (
			" | Page Up: more older" if self._has_older else ""
		)


class _EventDeletionConfirmation:
	def __init__(self, displayed_record: MaintenanceRecord):
		self._displayed_record = displayed_record
		self._consumed = False

	def confirm_deletion(self, record: MaintenanceRecord) -> bool:
		if self._consumed:
			return False
		self._consumed = True
		return record == self._displayed_record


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
