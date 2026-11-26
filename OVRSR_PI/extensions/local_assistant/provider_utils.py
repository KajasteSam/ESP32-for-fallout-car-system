"""Shared local executable/model validation and subprocess error formatting."""

import os
import shutil
from pathlib import Path

from .provider_errors import ProviderInitializationError


def resolve_executable(value: str, label: str) -> str:
	path = Path(value).expanduser()
	has_path_component = path.is_absolute() or "/" in value or "\\" in value
	if has_path_component:
		if not path.is_file():
			raise ProviderInitializationError(
				f"{label} executable was not found at the configured path: {path}"
			)
		if os.name != "nt" and not os.access(path, os.X_OK):
			raise ProviderInitializationError(
				f"{label} executable is not executable: {path}"
			)
		return str(path)
	resolved = shutil.which(value)
	if resolved is None:
		raise ProviderInitializationError(
			f"{label} executable '{value}' was not found on PATH."
		)
	return resolved


def validate_model_file(value: Path, label: str) -> Path:
	if not value.is_file():
		raise ProviderInitializationError(
			f"{label} model file does not exist or is not a file: {value}"
		)
	return value


def subprocess_failure_detail(stderr: object) -> str:
	if isinstance(stderr, bytes):
		detail = stderr.decode("utf-8", errors="replace")
	elif isinstance(stderr, str):
		detail = stderr
	else:
		detail = ""
	detail = " ".join(detail.split())
	return detail[:500] or "No error details were provided."
