"""Standalone SQLite-backed maintenance history and odometer tracking."""

from .models import MaintenanceRecord, MaintenanceRecordInput
from .maintenance_ui import MaintenanceHistoryUI
from .odometer import (
	ODOMETER_UNIT,
	OdometerCorrection,
	OdometerReading,
	OdometerReadingInput,
	OdometerReadingNotFoundError,
	OdometerSequenceError,
	OdometerStore,
	validate_reading,
)
from .odometer_page import (
	OdometerHistoryUI,
	draw_odometer_audit_page,
	draw_odometer_page,
	format_odometer_summary,
)
from .pygame_page import draw_maintenance_page, format_record_summary, wrap_text
from .store import (
	ConfirmationRequiredError,
	HumanDeletionConfirmer,
	MaintenanceStore,
	RecordNotFoundError,
	validate_record,
)

__all__ = [
	"ConfirmationRequiredError",
	"HumanDeletionConfirmer",
	"MaintenanceHistoryUI",
	"MaintenanceRecord",
	"MaintenanceRecordInput",
	"MaintenanceStore",
	"ODOMETER_UNIT",
	"OdometerCorrection",
	"OdometerHistoryUI",
	"OdometerReading",
	"OdometerReadingInput",
	"OdometerReadingNotFoundError",
	"OdometerSequenceError",
	"OdometerStore",
	"RecordNotFoundError",
	"draw_maintenance_page",
	"draw_odometer_audit_page",
	"draw_odometer_page",
	"format_odometer_summary",
	"format_record_summary",
	"validate_record",
	"validate_reading",
	"wrap_text",
]
