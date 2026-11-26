from dataclasses import dataclass
from itertools import count
import math
from queue import Empty, Full, Queue
from threading import Event, Lock, Thread
from typing import Literal

from .assistant import AssistantTurn, LocalAssistant


@dataclass(frozen=True)
class AssistantWorkerResult:
	request_id: int
	operation: Literal["transcript", "listen"]
	turn: AssistantTurn | None = None
	error_type: str | None = None
	error_message: str | None = None


@dataclass(frozen=True)
class _Request:
	request_id: int
	operation: Literal["transcript", "listen"]
	transcript: str | None = None
	wake_timeout: float = 0.25


class AssistantWorker:
	"""Runs voice/model work off the UI thread and delivers results through a pollable queue."""

	def __init__(self, assistant: LocalAssistant, *, max_pending_requests: int = 32):
		if type(max_pending_requests) is not int or max_pending_requests < 1:
			raise ValueError("Maximum pending requests must be a positive integer.")
		self._assistant = assistant
		self._requests: Queue[_Request] = Queue(maxsize=max_pending_requests)
		self._results: Queue[AssistantWorkerResult] = Queue()
		self._lock = Lock()
		self._stop_requested = Event()
		self._ids = count(1)
		self._thread: Thread | None = None
		self._stopping = False

	@property
	def is_running(self) -> bool:
		thread = self._thread
		return thread is not None and thread.is_alive()

	def start(self) -> None:
		with self._lock:
			if self._thread is not None:
				raise RuntimeError("Assistant worker cannot be started more than once.")
			self._thread = Thread(target=self._run, name="overseer-assistant", daemon=True)
			self._thread.start()

	def submit_transcript(self, transcript: str) -> int:
		return self._submit(_Request(next(self._ids), "transcript", transcript=transcript))

	def submit_listen(self, *, wake_timeout: float = 0.25) -> int:
		if isinstance(wake_timeout, bool) or not isinstance(wake_timeout, (int, float)):
			raise TypeError("Wake-word polling timeout must be numeric.")
		if not math.isfinite(wake_timeout) or wake_timeout <= 0:
			raise ValueError("Wake-word polling timeout must be finite and positive.")
		return self._submit(_Request(next(self._ids), "listen", wake_timeout=wake_timeout))

	def poll_results(self) -> list[AssistantWorkerResult]:
		results = []
		while True:
			try:
				results.append(self._results.get_nowait())
			except Empty:
				return results

	def stop(self, *, wait: bool = False, timeout: float = 1.0) -> bool:
		if wait and (
			isinstance(timeout, bool)
			or not isinstance(timeout, (int, float))
			or not math.isfinite(timeout)
			or timeout < 0
		):
			raise ValueError("Worker shutdown timeout must be finite and non-negative.")
		with self._lock:
			thread = self._thread
			if thread is None:
				return True
			if not self._stopping:
				self._stopping = True
				self._stop_requested.set()
		if wait:
			thread.join(timeout)
		return not thread.is_alive()

	def _submit(self, request: _Request) -> int:
		with self._lock:
			if self._thread is None or not self._thread.is_alive():
				raise RuntimeError("Assistant worker is not running.")
			if self._stopping:
				raise RuntimeError("Assistant worker is stopping.")
			try:
				self._requests.put_nowait(request)
			except Full as error:
				raise RuntimeError("Assistant worker request queue is full.") from error
		return request.request_id

	def _run(self) -> None:
		while True:
			if self._stop_requested.is_set():
				self._cancel_pending_requests()
				return
			try:
				request = self._requests.get(timeout=0.1)
			except Empty:
				continue
			if self._stop_requested.is_set():
				self._results.put(
					AssistantWorkerResult(
						request.request_id,
						request.operation,
						error_type="WorkerStopped",
						error_message="The assistant worker stopped before processing this request.",
					)
				)
				self._cancel_pending_requests()
				return
			try:
				if request.operation == "listen":
					turn = self._assistant.listen_once(wake_timeout=request.wake_timeout)
				else:
					turn = self._assistant.handle_transcript(request.transcript)
				result = AssistantWorkerResult(request.request_id, request.operation, turn=turn)
			except Exception as error:
				result = AssistantWorkerResult(
					request.request_id,
					request.operation,
					error_type=type(error).__name__,
					error_message=str(error) or "Assistant processing failed.",
				)
			self._results.put(result)
			if self._stop_requested.is_set():
				self._cancel_pending_requests()
				return

	def _cancel_pending_requests(self) -> None:
		while True:
			try:
				request = self._requests.get_nowait()
			except Empty:
				return
			self._results.put(
				AssistantWorkerResult(
					request.request_id,
					request.operation,
					error_type="WorkerStopped",
					error_message="The assistant worker stopped before processing this request.",
				)
			)
