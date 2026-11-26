"""Loopback-only adapter for an OpenAI-compatible llama.cpp server."""

import http.client
import json
import socket
from urllib.error import HTTPError, URLError
from urllib.request import (
	HTTPRedirectHandler,
	ProxyHandler,
	Request,
	build_opener,
)

from .contracts import LanguageModelProvider
from .provider_config import LlamaCppConfig
from .provider_errors import (
	ProviderExecutionError,
	ProviderResponseError,
	ProviderTimeoutError,
	ProviderUnavailableError,
)


_MAX_RESPONSE_BYTES = 4 * 1024 * 1024


class _RejectRedirects(HTTPRedirectHandler):
	def redirect_request(self, _request, _file_pointer, _code, _message, _headers, _new_url):
		return None


class LocalLlamaCppProvider(LanguageModelProvider):
	"""Calls only a configured localhost llama.cpp chat-completions endpoint."""

	def __init__(self, config: LlamaCppConfig):
		if not isinstance(config, LlamaCppConfig):
			raise TypeError("A LlamaCppConfig is required.")
		self._config = config
		self._opener = build_opener(ProxyHandler({}), _RejectRedirects())

	def respond(self, user_text: str) -> str:
		if not isinstance(user_text, str) or not user_text.strip():
			raise ValueError("Language-model input must be a non-empty string.")
		if len(user_text) > 4000:
			raise ValueError("Language-model input exceeds the 4000-character limit.")
		payload = {
			"model": self._config.model,
			"messages": [{"role": "user", "content": user_text}],
			"temperature": self._config.temperature,
			"top_p": self._config.top_p,
			"max_tokens": self._config.max_tokens,
			"stream": False,
		}
		request = Request(
			self._config.endpoint_url,
			data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
			headers={"Content-Type": "application/json", "Accept": "application/json"},
			method="POST",
		)
		try:
			response = self._opener.open(request, timeout=self._config.timeout_seconds)
			with response:
				status = getattr(response, "status", 200)
				if status != 200:
					raise ProviderExecutionError(
						f"Local llama.cpp server returned HTTP status {status}."
					)
				raw_response = response.read(_MAX_RESPONSE_BYTES + 1)
		except HTTPError as error:
			if 300 <= error.code < 400:
				raise ProviderExecutionError(
					"Local llama.cpp endpoint attempted a redirect; redirects are disabled."
				) from error
			raise ProviderExecutionError(
				f"Local llama.cpp server returned HTTP status {error.code}."
			) from error
		except URLError as error:
			if isinstance(error.reason, (socket.timeout, TimeoutError)):
				raise ProviderTimeoutError("Local llama.cpp request timed out.") from error
			raise ProviderUnavailableError(
				"Could not connect to the configured local llama.cpp server."
			) from error
		except (socket.timeout, TimeoutError) as error:
			raise ProviderTimeoutError("Local llama.cpp request timed out.") from error
		except OSError as error:
			raise ProviderUnavailableError(
				"Could not connect to the configured local llama.cpp server."
			) from error
		except http.client.HTTPException as error:
			raise ProviderUnavailableError(
				"Connection to the configured local llama.cpp server failed."
			) from error
		if not isinstance(raw_response, bytes):
			raise ProviderResponseError("Local llama.cpp returned a non-byte response body.")
		if len(raw_response) > _MAX_RESPONSE_BYTES:
			raise ProviderResponseError("Local llama.cpp response exceeded the size limit.")
		try:
			decoded = raw_response.decode("utf-8")
			result = json.loads(decoded)
		except (UnicodeDecodeError, json.JSONDecodeError) as error:
			raise ProviderResponseError("Local llama.cpp returned malformed JSON.") from error
		if not isinstance(result, dict):
			raise ProviderResponseError("Local llama.cpp returned an invalid response object.")
		if result.get("error"):
			raise ProviderExecutionError("Local llama.cpp reported a generation error.")
		choices = result.get("choices")
		if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
			raise ProviderResponseError("Local llama.cpp response has no chat completion choice.")
		message = choices[0].get("message")
		if not isinstance(message, dict):
			raise ProviderResponseError("Local llama.cpp response has no assistant message.")
		content = message.get("content")
		if not isinstance(content, str) or not content.strip():
			raise ProviderResponseError("Local llama.cpp returned an empty assistant response.")
		return content.strip()
