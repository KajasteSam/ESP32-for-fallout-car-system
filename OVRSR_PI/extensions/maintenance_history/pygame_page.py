from collections.abc import Mapping, Sequence

from .models import MaintenanceRecord


def format_record_summary(record: MaintenanceRecord) -> str:
	parts = ", ".join(record.parts_used) if record.parts_used else "none recorded"
	mileage = f"{record.mileage:,} km" if record.mileage is not None else "mileage not recorded"
	return (
		f"{record.service_date} | {mileage} | {record.maintenance_type} | "
		f"{record.description} | parts: {parts}"
	)


def wrap_text(text: str, font: object, max_width: int) -> list[str]:
	if not isinstance(text, str):
		raise TypeError("Text to wrap must be a string.")
	if max_width <= 0:
		raise ValueError("Maximum text width must be positive.")
	words = text.split()
	if not words:
		return [""]

	lines: list[str] = []
	current = ""
	for word in words:
		if font.size(word)[0] > max_width:
			if current:
				lines.append(current)
				current = ""
			chunks = _split_word(word, font, max_width)
			lines.extend(chunks[:-1])
			current = chunks[-1]
			continue
		candidate = f"{current} {word}".strip()
		if current and font.size(candidate)[0] > max_width:
			lines.append(current)
			current = word
		else:
			current = candidate
	if current:
		lines.append(current)
	return lines


def draw_maintenance_page(
	surface: object,
	fonts: Mapping[str, object],
	records: Sequence[MaintenanceRecord],
	*,
	selected_index: int = 0,
	scroll_offset: int = 0,
	status_message: str = "",
	page_status: str = "",
) -> None:
	"""Draw an independent Pygame page; the caller owns input, scrolling, and CRUD."""
	import pygame

	width, height = surface.get_size()
	if type(selected_index) is not int:
		raise TypeError("Selected record index must be an integer.")
	if type(scroll_offset) is not int or scroll_offset < 0:
		raise ValueError("Scroll offset must be a non-negative integer.")
	selected = min(max(selected_index, 0), len(records) - 1) if records else -1

	surface.fill((2, 8, 4))
	pygame.draw.rect(surface, (72, 255, 124), (24, 24, width - 48, height - 48), 2)
	surface.blit(fonts["title"].render("MAINTENANCE HISTORY", True, (72, 255, 124)), (48, 42))
	surface.blit(
		fonts["small"].render(
			"UP/DOWN select  WHEEL scroll  PGUP older  PGDN newer  N new  E edit  D delete",
			True,
			(25, 120, 55),
		),
		(48, 92),
	)
	if page_status:
		surface.blit(
			fonts["small"].render(page_status, True, (255, 190, 80)),
			(48, 116),
		)

	top = 148
	bottom = height - 100
	viewport_height = max(0, bottom - top)
	max_width = max(1, width - 96)
	lines = _record_lines(records, selected, fonts["body"], fonts["small"], max_width)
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
		surface.blit(
			fonts["small"].render(status_message, True, (255, 190, 80)),
			(48, height - 64),
		)


def _record_lines(
	records: Sequence[MaintenanceRecord],
	selected_index: int,
	body_font: object,
	small_font: object,
	max_width: int,
) -> list[tuple[str, str, tuple[int, int, int]]]:
	lines: list[tuple[str, str, tuple[int, int, int]]] = []
	for index, record in enumerate(records):
		color = (255, 190, 80) if index == selected_index else (72, 255, 124)
		mileage = f"{record.mileage:,} km" if record.mileage is not None else "mileage not recorded"
		header = f"{record.service_date} | {mileage} | {record.maintenance_type}"
		lines.extend((line, "body", color) for line in wrap_text(header, body_font, max_width))
		for label, value in (
			("Description", record.description),
			("Parts", ", ".join(record.parts_used) if record.parts_used else "none recorded"),
			("Notes", record.notes or "none"),
		):
			lines.extend(
				(line, "small", (25, 120, 55))
				for line in wrap_text(f"{label}: {value}", small_font, max_width)
			)
		lines.append(("", "small", (25, 120, 55)))
	return lines


def _split_word(word: str, font: object, max_width: int) -> list[str]:
	chunks: list[str] = []
	remaining = word
	while remaining:
		low, high = 1, len(remaining)
		while low < high:
			middle = (low + high + 1) // 2
			if font.size(remaining[:middle])[0] <= max_width:
				low = middle
			else:
				high = middle - 1
		chunks.append(remaining[:low])
		remaining = remaining[low:]
	return chunks
