from typing import Literal

import httpx
from PySide6.QtCore import QThread, Signal


class RequestThread(QThread):
	response = Signal(object, int)
	error = Signal(str)

	def __init__(self, url: str, method: Literal["GET", "POST", "DELETE", "PATCH"], headers: dict[str, str] | None, params: dict | None = None, body: dict | None = None):
		super().__init__()
		self._url = url
		self._method = method
		self._body = body
		self._headers = headers
		self._params = params


	def run(self):
		try:
			response = httpx.request(self._method, self._url, json = self._body, headers = self._headers, params = self._params)
		except httpx.HTTPError as e:
			self.error.emit(str(e))
			return

		try:
			data = response.json()
		except ValueError:
			data = {}

		self.response.emit(data, response.status_code)
