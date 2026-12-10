import datetime
import json
import logging
import queue
import sys
import threading
from functools import partial

import httpx_ws
from PySide6 import QtCore, QtGui, QtWidgets
from PySide6.QtCore import QSize, QThread, Signal

from modules.api_requests import RequestThread


class WsThread(QThread):
	message = Signal(dict)

	def __init__(self, url: str, headers: dict):
		super().__init__()
		self._url = url
		self._stop = threading.Event()
		self._headers = headers
		self.delay = [3, 5, 10, 15, 25, 30]

	def run(self):
		iteration = 0
		while not(self._stop.is_set()) and iteration <= len(self.delay) - 1:
			try:
				with httpx_ws.connect_ws(self._url, headers = self._headers) as ws:
					iteration = 0
					while not(self._stop.is_set()):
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
			except Exception as e:
				logger.error(e)

			self._stop.wait(self.delay[iteration])
			iteration += 1

	def stop(self):
		self._stop.set()

class MyWidget(QtWidgets.QWidget):

	# # #################
	# # # Инициализация #
	# # #################

	def __init__(self, token: str):
		super().__init__()

		# Зона переменных
		self._hide_menu_threshold = 400
		self._message_max_width = 320
		self._token = token
		self._threads = set()
		self._cur_id = -1
		self.max_index = 0
		self.username = "neoniche"

		# Зона определения основного лейаута
		self.main_layout = QtWidgets.QHBoxLayout(self)
		self.main_layout.setContentsMargins(0, 0, 0, 0)
		self.main_layout.setSpacing(0)


		# Зона определения лейаута с меню выбора
		select_container = QtWidgets.QWidget()
		self.select_panel = QtWidgets.QVBoxLayout(select_container)
		self.select_panel.setContentsMargins(0, 0, 0, 0)
		self.select_panel.setSpacing(0)


		# Зона определения виджета для скроллинга групп
		self.scroll_area = QtWidgets.QScrollArea()
		self.scroll_area.setWidgetResizable(True)
		self.scroll_area.setWidget(select_container)


		# Зона определения мета-меню
		self.meta_container = QtWidgets.QWidget()
		self.meta_panel = QtWidgets.QVBoxLayout(self.meta_container)
		self.meta_panel.setContentsMargins(0, 0, 0, 0)
		self.meta_panel.setSpacing(0)


		self.main_layout.addWidget(self.scroll_area, 3)
		self.main_layout.addWidget(self.meta_container, 7)

		# Зона определения основный частей приложения
		info_panel = QtWidgets.QLabel("TEST TEXT")
		info_panel.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
		info_panel.setMaximumHeight(50)
		info_panel.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
		info_panel.setStyleSheet("background-color: #1E1E2E;")


		# Зона для прокрутки сообщений

		self.message_scroll_area = QtWidgets.QScrollArea()
		self.message_scroll_area.setWidgetResizable(True)

		# Часть с сообщениями

		self.content_container = QtWidgets.QWidget()
		# content_container.setStyleSheet("border: 1px solid green;")
		self.content_container.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
		self.content_panel = QtWidgets.QVBoxLayout(self.content_container)
		self.content_panel.setAlignment(QtCore.Qt.AlignmentFlag.AlignTop | QtCore.Qt.AlignmentFlag.AlignLeft)

		self.message_scroll_area.setWidget(self.content_container)

		self._ws = WsThread("ws://192.168.1.143:9801", {"Authorization": f"Bearer {self._token}"})
		self._ws.message.connect(self.on_ws_message)
		self._ws.start()


		self.meta_panel.addWidget(info_panel)
		self.meta_panel.addWidget(self.message_scroll_area)

		QtCore.QTimer.singleShot(1, self.update_chats_list)



	# # ##########
	# # # Ивенты #
	# # ##########

	def resizeEvent(self, event: QtGui.QResizeEvent, /) -> None:
		self.update_select_panel_width(event.size().width())

	def showEvent(self, event: QtGui.QShowEvent, /) -> None:
		self.update_select_panel_width(self.size().width())
		handler = self.windowHandle()

		if handler:
			handler.screenChanged.connect(self.screenChangedEvent)

	def screenChangedEvent(self, screen):
		if not screen:
			return

		self.update_hide_menu_threshold(screen.size().width())

	def closeEvent(self, event: QtGui.QCloseEvent, /) -> None:
		self._ws.stop()
		self._ws.wait(3000)
		super().closeEvent(event)

	# # #########
	# # # Слоты #
	# # #########

	@QtCore.Slot()
	def on_button_clicked(self, widget: QtWidgets.QAbstractButton):
		self.clear_layout(self.content_panel)
		req = RequestThread("http://192.168.1.143:8080/get_messages", "GET", {"Authorization": f"Bearer {self._token}"}, params = {"chat_id": widget.property("chat_id"), "since": widget.property("last_message_id")})
		logger.info(widget.property("chat_id"))
		self._threads.add(req)
		self.last_message_id = widget.property("last_message_id")
		req.response.connect(self.process_response)
		req.finished.connect(lambda r=req: self._threads.discard(r))
		req.start()

	@QtCore.Slot()
	def on_ws_message(self, message: object, status: int):
		logger.info(f"{status}: {message}")

	@QtCore.Slot()
	def create_chat_buttons(self, data: object, status: int):

		if status != 200:
			logger.error("Error while getting groups")

		if not(isinstance(data, dict)):
			logger.error("Invalid groups recieved")
			logger.info(data)
			logger.info(type(data))
			# TODO: Добавить автоматический запрос нового токена по refresh
			app.quit()

		if not isinstance(data, dict):
			logger.error(f"An unexpected error occured. {data}")
			sys.exit()

		data_l: list = data.get('data', []) # type: ignore

		for i in data_l:
			if not(isinstance(i, dict)) or 'type' not in i:
				logger.warning(f"Group {i} is invalid ({type(i)} instead of dict)")
				continue
			button = QtWidgets.QPushButton(i.get("title", ""))
			button.setProperty("chat_id", str(i.get("pubid", "")))
			button.setProperty("last_message_id", -1)
			button.clicked.connect(partial(self.on_button_clicked, widget = button))
			button.setFixedHeight(80)
			button.setSizePolicy(QtWidgets.QSizePolicy.Policy.Minimum, QtWidgets.QSizePolicy.Policy.Expanding)
			self.select_panel.addWidget(button)
		self.select_panel.addStretch()

	@QtCore.Slot()
	def update_current_chat(self, obj: object, status: int):
		logger.info(obj)

	# # #####################
	# # # Кастомные функции #
	# # #####################


	def clear_layout(self, layout: QtWidgets.QLayout):
		while layout.count():
			item = layout.takeAt(0)

			widget = item.widget() # type: ignore

			if widget is not None:
				widget.deleteLater()


	def update_chats_list(self):
		req = RequestThread("http://192.168.1.143:8080/get_chats", "GET", {"Authorization": f"Bearer {self._token}"})
		self._threads.add(req)
		req.response.connect(self.create_chat_buttons)
		req.finished.connect(lambda r=req: self._threads.discard(r))
		req.start()


	def process_response(self, response: object, status: int):

		if isinstance(response, str):
			response = json.loads(response)

		data = response.get("data") # type: ignore

		if data is None:
			return

		for i in range(len(data)): # Предполагается струкура {'data': {'%chat_id%': [{%MESSAGE%}, {%MESSAE%}, {%MESSAGE%}, ...]}}, если ничего не поломается она приходит всегда

			msg = Message(
						body = (data[i]).get("body"),
						sender = (data[i]).get("sender"),
						sent_at = (data[i]).get("created_at")
					)

			print("msg:", msg.sizeHint(), msg.size())
			print("max width:", msg.maximumWidth())
			print("container:", self.content_container.width())

			in_chat_id = data[i].get("in_chat_id")

			self.content_panel.insertWidget(in_chat_id, msg)



	# 2 метода для скрытия/показа меню выбора групп

	def update_select_panel_width(self, width: int):

		if width > self._hide_menu_threshold and self.scroll_area.isVisible():
			self._message_max_width = round(width * 0.33)
			self.scroll_area.setMaximumWidth(round(width * 0.33))

		elif width > self._hide_menu_threshold and not(self.scroll_area.isVisible()):
			self.scroll_area.setVisible(True)

		elif width < self._hide_menu_threshold:
			self._message_max_width = round(width * 0.5)
			self.scroll_area.setVisible(False)

	def update_hide_menu_threshold(self, width: int):

		self._hide_menu_threshold = round(width * 0.5)
		logger.debug(f"Updated hide_menu_threshold. New value: {round(width * 0.5)}")



class Message(QtWidgets.QWidget):
	def __init__(self, body: str = "", sender: str = "", sent_at: int = 0):
		super().__init__()
		self.main_layout = QtWidgets.QHBoxLayout(self)
		self.main_container = QtWidgets.QWidget()
		self.main_layout.addWidget(self.main_container)
		self.main = QtWidgets.QVBoxLayout(self.main_container)
		self.main_container.setStyleSheet("border-radius: 12px; background: #1E1E2E")

		self.max_width = 800

		self.setMaximumWidth(self.max_width)

		sender_info = QtWidgets.QLabel(sender, alignment = QtCore.Qt.AlignmentFlag.AlignLeft)
		sender_info.setStyleSheet("font-size: 16px")

		self.message = QtWidgets.QLabel(body)
		self.message.setContentsMargins(1, 1, 1, 1)
		self.message.setWordWrap(True)
		self.message.setStyleSheet("font-size: 18px")
		self.message.setSizePolicy(
			QtWidgets.QSizePolicy.Policy.Minimum,
			QtWidgets.QSizePolicy.Policy.Minimum
		)

		self.message.setMaximumWidth(self.max_width)
		sent_at_info = QtWidgets.QLabel(str(datetime.datetime.fromtimestamp(sent_at).strftime("%H:%M, %d.%m.%y")))
		sent_at_info.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight)

		sent_at_info.setStyleSheet("font-size: 10px;")

		self.main.addWidget(sender_info)
		self.main.addWidget(self.message)
		self.main.addWidget(sent_at_info)



logging.basicConfig(
		level=logging.DEBUG,
   	format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    	datefmt="%H:%M:%S",
		stream = sys.stdout
	)

logger = logging.getLogger(__name__)

if __name__ == '__main__':

	app = QtWidgets.QApplication()
	# app.setStyleSheet("QWidget { border: 1px solid red; font-size: 16px }")

	widget = MyWidget(sys.argv[1])
	widget.resize(app.primaryScreen().size())
	widget.show()
	logger.info("App started")

	sys.exit(app.exec())
