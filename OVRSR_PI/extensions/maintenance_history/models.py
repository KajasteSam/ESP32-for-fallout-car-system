from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class MaintenanceRecordInput:
	service_date: str
	mileage: int | None
	maintenance_type: str
	description: str
	parts_used: Sequence[str] = ()
	notes: str = ""


@dataclass(frozen=True)
class MaintenanceRecord:
	record_id: int
	service_date: str
	mileage: int | None
	maintenance_type: str
	description: str
	parts_used: tuple[str, ...]
	notes: str
	created_at: str
	updated_at: str

	def to_dict(self) -> dict[str, object]:
		return {
			"record_id": self.record_id,
			"service_date": self.service_date,
			"mileage": self.mileage,
			"maintenance_type": self.maintenance_type,
			"description": self.description,
			"parts_used": list(self.parts_used),
			"notes": self.notes,
			"created_at": self.created_at,
			"updated_at": self.updated_at,
		}
