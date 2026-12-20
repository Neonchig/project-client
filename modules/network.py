import json
import logging
import queue
import sys
import threading
from time import sleep
from typing import Literal

import httpx
import httpx_ws
from PySide6.QtCore import QThread, Signal

from modules.config import read_config, write_config
from modules.security import get_refresh_token, get_token, set_refresh_token, set_token

logging.basicConfig(
		level=logging.DEBUG,
   	format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    	datefmt="%H:%M:%S",
		stream = sys.stdout
	)

logger = logging.getLogger(__name__)

class RequestThread(QThread):
	response = Signal(object, int)
	error = Signal(int)
	login_needed = Signal()
	logged_in = Signal()

	def __init__(self, username: str, endpoint: str, method: Literal["GET", "POST", "DELETE", "PATCH"], params: dict | None = None, body: dict | None = None):
		super().__init__()

		self._conf = read_config()
		_username = self._conf.get('username')
		_base_url = self._conf.get("base-host")
		_api_port = self._conf.get("api-port")
		_ssl = self._conf.get("ssl")
		if _username is None:
			logger.error("Username not set. Cannot continue.")
			sys.exit(-1)
		if _base_url is None:
			logger.error("base-host not set. Cannot continue.")
			sys.exit(-1)
		if _api_port is None:
			logger.error("api-port not set. Cannot continue.")
			sys.exit(-1)
		if _ssl is None:
			logger.error("ssl not set. Cannot continue.")
			sys.exit(-1)

		self._username = _username.lower()
		self._auth = f"Bearer {get_token(self._username)}"
		self._refresh = get_refresh_token(self._username)

		self._base_url = ("https" if _ssl else "http") + "://" + _base_url + ":" + str(_api_port)
		self._method = method
		self._body = body
		self._params = params
		self._endpoint = endpoint
		self._stop = threading.Event()
		self._url = ("https" if _ssl else "http") + "://" + _base_url + ":" + str(_api_port) + endpoint
		self.delay = [3, 5, 7, 10, 15, 20, 30]

	def update_tokens(self):
		for i in self.delay:
			try:
				logger.info(f"sending request to /refresh with {self._refresh}")
				response = httpx.request(
					"POST",
					(self._base_url + "/refresh"),
					json = {
						"refresh_token": self._refresh,
						"username": self._username
					}
				)
				if response.status_code == 401: # ! T_T
					break

				if response.status_code == 200:
					out = response.json()
					token = out.get("bearer")
					refresh = out.get("refresh_token")
					logger.info(f"token: {type(token)}, refresh: {type(refresh)}")
					set_token(self._username, token)
					set_refresh_token(self._username, refresh)
					self._auth = f"Bearer {token}"
					self._refresh = refresh
					self.updated = True
					return

			except httpx.HTTPError as e:
				logger.error(e)
				self.updated = False
				return
		else:
			logger.error("Unable to connect to server. Please try again later")
			self.updated = False
			return

		self.updated = False

	def run(self):
		self.updated: bool | None = None
		run_flag = True
		for i in self.delay:
			if self._auth != "Bearer " and self.updated != False and self._endpoint != "/login":
				try:
					logger.info(f"sending request with {self._auth}")
					logger.info(self._url)
					response = httpx.request(self._method, self._url, json = self._body, headers = {"Authorization": self._auth.strip()}, params = self._params)
					logger.info(f"{self._method} {self._url}: {response.status_code} {response.text}")

					if response.status_code == 401 and self._endpoint not in ("/refresh", "/login"):
						self.update_tokens()
						continue

					if response.status_code == 401 and self._endpoint == "/refresh":
						self.updated = False
						run_flag = False
						break

					if response:
						break

				except httpx.HTTPStatusError as e:
					match e.response.status_code:
						case 404:
							self.error.emit(404)
							return
						case _:
							logger.info(f" status error: {e.response.status_code}")
					continue

				except httpx.HTTPError as e:
					logger.info(e)
					self.error.emit(str(e))
					sleep(i)
					continue

			elif self._endpoint == "/login":
				logger.info("sending login request")
				response = httpx.request(self._method, self._url, json = self._body, headers = {"Authorization": self._auth.strip()}, params = self._params)

				logger.info(f"{self._method} {self._url}: {response.status_code}")
				data: dict = response.json()

				match response.status_code:
					case 401:
						self.response.emit({}, 401)
						return

					case 200:
						refresh = data.get("refresh_token")
						token = data.get("bearer")
						if token is None or refresh is None:
							self.response.emit({}, 401)
							return

						set_refresh_token(self._username, refresh)
						set_token(self._username, token)
						self._conf["username"] = self._username
						write_config(self._conf)
						self.logged_in.emit()
						logger.info("logged_in signal emitted")
						return

					case 404:
						self.response.emit({}, 404)

			elif not(self._stop.is_set()) and (self._auth == "Bearer "):
				self.update_tokens()
				if self.updated == True:
					continue
				elif self.updated == False:
					self.login_needed.emit()
					return

			elif self.updated == False:
				self.login_needed.emit()
				return


		else:
			logger.error("Max tries number reached. Cannot proceed.")
			sys.exit(-1)

		if run_flag:
			try:
				data = response.json()
			except ValueError:
				data = {}

			self.response.emit(data, response.status_code)
			return

		if not(self._stop.is_set()):
			if self.updated == False:
				logger.info("login_needed emitted")
				self.login_needed.emit()
			elif self.updated == True:
				logger.info("logged_in emitted")
				self.logged_in.emit()

	def stop(self):
		self._stop.set()


class WsThread(QThread):
	message = Signal(dict)
	error = Signal(str)

	def __init__(self):
		super().__init__()

		conf = read_config()
		_base_url = conf.get("base-host")
		_ws_port = conf.get("ws-port")
		_ssl = conf.get("ssl")
		_username = conf.get('username')

		if _username is None:
			logger.error("Username not set. Cannot continue.")
			sys.exit(-1)

		if _base_url is None:
			logger.error("base-host not set. Cannot continue.")
			sys.exit(-1)
		if _ws_port is None:
			logger.error("api-port not set. Cannot continue.")
			sys.exit(-1)
		if _ssl is None:
					logger.error("ssl not set. Cannot continue.")
					sys.exit(-1)

		self._username = _username.lower()
		self._proto = "wss" if _ssl else "ws"
		self._url = self._proto + "://" + _base_url + ":" + str(_ws_port)
		self._stop = threading.Event()
		self._auth = f"Bearer {get_token(self._username)}"
		self.delay = [3, 5, 7, 10, 15, 20, 30]

	def run(self):
		iteration = 0
		if self._auth == "Bearer ":
			self.error.emit(422)
			return
		while not(self._stop.is_set()) and iteration <= len(self.delay) - 1:
			try:
				logger.info(f"sending ws request with {self._auth}")
				logger.info(f"username: {self._username}")
				with httpx_ws.connect_ws(self._url, headers = {"Authorization": f"{self._auth}"}) as ws:
					iteration = 0
					while not(self._stop.is_set()) and not self.isInterruptionRequested():
						msg = ""
						try:
							msg = ws.receive_text(timeout = 1.0)
							json_msg = json.loads(msg)
							self.message.emit(json_msg)
						except queue.Empty:
							continue

						except json.JSONDecodeError:
							logger.warning(f"DecodeError with message {msg}")
			except httpx_ws.WebSocketDisconnect:
				logger.info("WS Disconnected")
			except httpx.LocalProtocolError:
				self.error.emit("auth invalid")
			except httpx_ws.WebSocketUpgradeError:
				self.error.emit("auth invalid")

			self._stop.wait(self.delay[iteration])
			iteration += 1

	def stop(self):
		self._stop.set()
