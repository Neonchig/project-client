import datetime
import json
import logging
import sys
import threading
from functools import partial
from pathlib import Path

from PySide6 import QtCore, QtGui, QtSvgWidgets, QtWidgets
from PySide6.QtSvg import QSvgRenderer

from modules.config import read_config, write_config
from modules.network import RequestThread, WsThread
from modules.security import get_refresh_token, get_token

def clear_layout(layout: QtWidgets.QLayout):
	while layout.count():
		item = layout.takeAt(0)

		widget = item.widget() # type: ignore

		if widget is not None:
			widget.deleteLater()

def get_icon(path):
    with open(path, "r", encoding="utf-8") as f:
        svg = f.read()
    renderer = QSvgRenderer(QtCore.QByteArray(svg.encode()))
    pm = QtGui.QPixmap(1024, 1024)
    pm.fill(0)  # прозрачный фон
    p = QtGui.QPainter(pm)
    renderer.render(p)
    p.end()
    return QtGui.QIcon(pm)

class MainMenu(QtWidgets.QWidget):
	login_needed = QtCore.Signal()
	close_requested = QtCore.Signal()
	update_title = QtCore.Signal(str, str)

	# # #################
	# # # Инициализация #
	# # #################

	def __init__(self):
		super().__init__()
		# Зона переменных
		self._conf = read_config()
		self._hide_menu_threshold = 400
		self._message_max_width = 320
		self._username = self._conf.get("username", "")

		if self._username == "":
			logger.warning("Username not set in config.json.")

		self._authorization = get_token(self._username)
		self._refresh = get_refresh_token(self._username)

		self._threads: set[RequestThread | WsThread] = set()
		self._chat_id = ""
		self._max_index = -1
		self._base_host = self._conf.get("base-host")
		self._ws_port = self._conf.get("ws-port")
		self._api_port = self._conf.get("api-port")
		self._ws_protocol = "wss" if self._conf.get("ssl") else "ws"
		self._api_protocol = "https" if self._conf.get("ssl") else "http"

		self.get_id()

		self.setWindowTitle(f"Min - {self._username}")
		self.setWindowIcon(QtGui.QIcon("./static/icon.svg"))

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
		self.info_panel = QtWidgets.QLabel("")
		self.info_panel.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
		self.info_panel.setMaximumHeight(50)
		self.info_panel.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
		self.info_panel.setStyleSheet("background-color: #1E1E2E;")
		self.info_panel.setTextInteractionFlags(QtGui.Qt.TextInteractionFlag.TextSelectableByMouse)


		# Зона для прокрутки сообщений

		self.message_scroll_area = QtWidgets.QScrollArea()
		self.message_scroll_area.setWidgetResizable(True)

		# Часть с сообщениями

		self.content_container = QtWidgets.QWidget()
		self.content_container.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
		self.content_panel = QtWidgets.QVBoxLayout(self.content_container)
		self.content_panel.setAlignment(QtCore.Qt.AlignmentFlag.AlignTop | QtCore.Qt.AlignmentFlag.AlignLeft)

		self.send_message_container = QtWidgets.QWidget()
		self.send_message_container.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Minimum)
		self.send_message_container.setMaximumHeight(64)
		self.send_message_panel = QtWidgets.QHBoxLayout(self.send_message_container)
		self.send_message_panel.setContentsMargins(0, 0, 0, 0)

		self.message = QtWidgets.QLineEdit(placeholderText = "Введите сообщение")
		self.message.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Minimum)

		send_btn = QtWidgets.QPushButton()
		send_btn.setFixedSize(64, 64)
		send_btn.clicked.connect(self.send_message)

		send_btn_container = QtWidgets.QHBoxLayout(send_btn)
		send_btn_svg = QtSvgWidgets.QSvgWidget("static/send-btn.svg")
		send_btn_container.addWidget(send_btn_svg)

		self.send_message_panel.addWidget(self.message)
		self.send_message_panel.addWidget(send_btn, alignment = QtCore.Qt.AlignmentFlag.AlignRight)

		self.message_scroll_area.setWidget(self.content_container)

		self._ws = WsThread()
		self._ws.message.connect(self.on_ws_message)
		self._ws.error.connect(self.process_ws_error)
		self._threads.add(self._ws)
		self._ws.finished.connect(self._on_thread_finished)
		self._ws.start()


		self.meta_panel.addWidget(self.info_panel)
		self.meta_panel.addWidget(self.message_scroll_area)
		self.meta_panel.addWidget(self.send_message_container)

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


	# # #########
	# # # Слоты #
	# # #########

	@QtCore.Slot()
	def open_popup(self):
		dialog = CreateChatWidget(self._username)
		dialog.update_chats.connect(lambda: self.update_chats_list())
		dialog.exec()

	@QtCore.Slot()
	def send_message(self):
		msg = self.message.text()
		if msg == "" or self._chat_id == "":
			pass
		else:
			req = RequestThread(self._username, "/send", "POST", body = {"chat_id": self._chat_id, "message": msg.strip()})
			req.error.connect(lambda data, status: logger.error(f"{status}: {data}"))
			req.run()
			self.message.setText("")

	@QtCore.Slot()
	def process_ws_error(self, error: str):
		match error:
			case "auth invalid":
				self._ws.stop()

	@QtCore.Slot()
	def on_button_clicked(self, widget: QtWidgets.QAbstractButton):
		if widget.property("chat_id") != self._chat_id:
			clear_layout(self.content_panel)
			self._max_index = -1

			req = RequestThread(
				username = self._username,
				endpoint = "/get_messages",
				method = "GET",
				params = {
					"chat_id": widget.property("chat_id"),
					"since": self._max_index
				}
			)
			self._chat_id = widget.property("chat_id")
			logger.info(widget.property("chat_id"))
			self._threads.add(req)
			self.info_panel.setText(f"{widget.property("chat_name")} ({widget.property("chat_id")})")
			req.response.connect(self.process_response)
			req.finished.connect(self._on_thread_finished)
			self._threads.add(req)
			req.login_needed.connect(self.login_needed)
			req.start()

	@QtCore.Slot()
	def on_ws_message(self, message: dict):
		if str(message.get("chat_id")) != self._chat_id:
			pass # Оповещения?

		else:

			req = RequestThread(
				username = self._username,
				endpoint = "/get_messages",
				method = "GET",
				params = {
					"chat_id": self._chat_id,
					"since": self._max_index
				}
			)

			self._threads.add(req)

			req.response.connect(self.process_response)
			req.finished.connect(self._on_thread_finished)
			req.login_needed.connect(self.login_needed)

			self._threads.add(req)
			req.start()


	@QtCore.Slot()
	def create_chat_buttons(self, data: object, status: int):

		if status == 401:
			logger.error("401 Unauthorized")
			self.login_needed.emit()
			return


		if not(isinstance(data, dict)):
			logger.error("Invalid groups recieved")

		clear_layout(self.select_panel)

		if self._conf.get("debug", False):
			btn = QtWidgets.QPushButton("Emit login_needed")
			btn.clicked.connect(self.login_needed)
			btn.setFixedHeight(80)
			btn.setSizePolicy(QtWidgets.QSizePolicy.Policy.Minimum, QtWidgets.QSizePolicy.Policy.Expanding)
			self.select_panel.addWidget(btn, alignment = QtCore.Qt.AlignmentFlag.AlignTop)

		data_l: list = data.get('data', []) # type: ignore

		for i in data_l:
			if not(isinstance(i, dict)) or 'type' not in i:
				logger.warning(f"Group {i} is invalid: ({type(i)} instead of dict)")
				continue
			button = QtWidgets.QPushButton(i.get("title", ""))
			button.setProperty("chat_id", str(i.get("pubid", "")))
			button.setProperty("chat_name", i.get("title", ""))
			button.clicked.connect(partial(self.on_button_clicked, widget = button))
			button.setFixedHeight(80)
			button.setSizePolicy(QtWidgets.QSizePolicy.Policy.Minimum, QtWidgets.QSizePolicy.Policy.Expanding)
			self.select_panel.addWidget(button)

		self.select_panel.addStretch()

		join_chat_container = QtWidgets.QWidget()
		join_chat_layout = QtWidgets.QVBoxLayout(join_chat_container)

		join_chat_hint = QtWidgets.QLabel("Вступить в чат")

		input_container = QtWidgets.QWidget()
		input_panel = QtWidgets.QHBoxLayout(input_container)

		create_chat_button = QtWidgets.QPushButton("+")
		create_chat_button.pressed.connect(self.open_popup)

		self.join_chat_input = EnterHandleTextEdit(placeholderText = "ID группы, enter для вступления")
		input_panel.addWidget(self.join_chat_input, 9)
		input_panel.addWidget(create_chat_button, 1)

		self.join_chat_status = QtWidgets.QLabel("")

		self.join_chat_input.enter.connect(self.send_join_chat_request)

		join_chat_layout.addWidget(join_chat_hint)
		join_chat_layout.addWidget(input_container)
		join_chat_layout.addWidget(self.join_chat_status)

		self.select_panel.addWidget(join_chat_container)

	@QtCore.Slot()
	def send_join_chat_request(self):
		chat_id = self.join_chat_input.text().lower()
		req = RequestThread(self._username, "/join", "POST", body = {"chat_id": chat_id})
		req.response.connect(self.process_chat_join_response)
		req.run()

	@QtCore.Slot()
	def process_chat_join_response(self, data: object, status: int): # по хорошему бы сразу кнопку закинуть, но пока нет
		match status:
			case 404:
				self.join_chat_status.setText("Чат с этим id не найден")
			case 200:
				self.update_chats_list()
				self.join_chat_input.setText("")
			case _:
				logger.warning(f"got error while joining chat: {status}")

	@QtCore.Slot()
	def _on_thread_finished(self):
		try:
			t = self.sender()
			t.deleteLater()
			self._threads.discard(t)
		except AttributeError:
			pass

	@QtCore.Slot()
	def process_get_id(self, data, status):
		self.id = data

	# # #####################
	# # # Кастомные функции #
	# # #####################

	def get_id(self):
		req = RequestThread(self._username, "/id", "GET", params = {"username": self._username})
		req.response.connect(self.process_get_id)
		req.run()

	def update_chats_list(self):
		req = RequestThread(
			username = self._username,
			endpoint = "/get_chats",
			method = "GET"
		)

		self._threads.add(req)
		req.response.connect(self.create_chat_buttons)
		req.login_needed.connect(self.login_needed)
		self._threads.add(req)
		req.finished.connect(self._on_thread_finished)
		req.start()


	def process_response(self, response: object, status: int):

		if isinstance(response, str):
			response = json.loads(response)

		data = response.get("data") # type: ignore

		if data is None:
			return



		for i in range(len(data)): # Предполагается струкура {'data': {'%chat_id%': [{%MESSAGE%}, {%MESSAE%}, ...]}}, если ничего не поломается она приходит всегда

			msg = Message(
						body = (data[i]).get("body"),
						sender = (data[i]).get("sender"),
						sent_at = (data[i]).get("created_at")
					)

			in_chat_id = data[i].get("in_chat_id")
			self._max_index = max((data[i]).get("seq"), self._max_index)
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



class LoginWidget(QtWidgets.QWidget):

	logged_in = QtCore.Signal()
	reg_redir = QtCore.Signal()

	def __init__(self, *args, **kwargs):
		n = 2 # скейлинг логотипа
		super().__init__(*args, **kwargs)

		self._threads: set[RequestThread | WsThread] = set()
		self._conf = read_config()

		main_layout = QtWidgets.QHBoxLayout(self)

		form_container = QtWidgets.QWidget()
		form_layout = QtWidgets.QVBoxLayout(form_container)

		self.login_input = QtWidgets.QLineEdit(placeholderText = "Введите логин", text = self._conf.get("username", ""))

		self.password_input = QtWidgets.QLineEdit(placeholderText = "Введите пароль")
		self.password_input.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)

		checkbox_container = QtWidgets.QWidget()
		checkbox_layout = QtWidgets.QHBoxLayout(checkbox_container)

		logo_container = QtWidgets.QWidget()
		logo_layout = QtWidgets.QHBoxLayout(logo_container)

		logo = QtSvgWidgets.QSvgWidget("static/logo.svg")
		logo.setMinimumSize(184 * n, 64 * n)
		logo.setFixedSize(184 * n, 64 * n)

		logo_layout.addWidget(logo, alignment = QtCore.Qt.AlignmentFlag.AlignCenter)

		see_password_checkbox = QtWidgets.QCheckBox()
		see_password_checkbox.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Minimum)
		see_password_checkbox.setStyleSheet("""
		    QCheckBox::indicator {
		        width: 28px;
		        height: 28px;
		        border: 2px solid #4a90e2;
		        border-radius: 6px;
		        background-color: #ffffff;
		    }
		    QCheckBox::indicator:checked {
		        background-color: #4a90e2;
		    }
		""")
		see_password_checkbox.checkStateChanged.connect(self.change_password_state)

		checkbox_info = QtWidgets.QLabel(checkbox_container, text = "Показывать вводимый пароль")

		checkbox_layout.addWidget(see_password_checkbox, 1)
		checkbox_layout.addWidget(checkbox_info, 19)

		login_button = QtWidgets.QPushButton("Вход")
		login_button.clicked.connect(self.send_login_request)

		register_button = QtWidgets.QPushButton("Регистрация")
		register_button.pressed.connect(self.reg_redir)

		self.additional_info = QtWidgets.QLabel("")

		form_layout.addWidget(logo_container)
		form_layout.addStretch()
		form_layout.addWidget(self.login_input)
		form_layout.addWidget(self.password_input)
		form_layout.addWidget(checkbox_container)
		form_layout.addWidget(login_button)
		form_layout.addWidget(self.additional_info, alignment = QtCore.Qt.AlignmentFlag.AlignCenter)
		form_layout.addWidget(register_button)
		form_layout.addStretch()

		main_layout.addWidget(QtWidgets.QWidget(), 3)
		main_layout.addWidget(form_container, 4)
		main_layout.addWidget(QtWidgets.QWidget(), 3)

	@QtCore.Slot()
	def _on_thread_finished(self):
		t = self.sender()
		t.deleteLater()
		self._threads.discard(t)

	# Обертка для остановки потоков
	def finish_thread(self, thread: RequestThread | WsThread, threads: set):
		thread.stop()
		threads.discard(thread)


	@QtCore.Slot()
	def change_password_state(self, state: QtCore.Qt.CheckState):
		match state:
			case QtCore.Qt.CheckState.Checked:
				self.password_input.setEchoMode(QtWidgets.QLineEdit.EchoMode.Normal)
			case QtCore.Qt.CheckState.Unchecked:
				self.password_input.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)


	@QtCore.Slot()
	def send_login_request(self):
		self._username = self.login_input.text().lower()
		password = self.password_input.text()
		req = RequestThread(self._username, "/login", "POST", body = {"username": self._username, "password": password})
		req.response.connect(self.process_response)
		req.error.connect(lambda e: logger.error(e))
		req.finished.connect(self._on_thread_finished)
		req.logged_in.connect(self.logged_in)
		self._threads.add(req)
		req.start()

	@QtCore.Slot()
	def log_in(self):
		self._conf["username"] = self.login_input.text().lower()
		write_config(self._conf, mode = "PERSIST")
		self.logged_in.emit()

	@QtCore.Slot()
	def process_response(self, data: object, status: int):
		logger.info(f"login info - {status}: {data}")
		match status:
			case 401:
				logger.warning("incorrect login or password")
				self.additional_info.setText("Неверный логин или пароль.\nПроверьте поля и повторите попытку.")
				self.password_input.setText("")
			case 404:
				logger.warning("User not found")
				self.additional_info.setText("Пользователя с таким именем не существует")
			case _:
				logger.error(f"Unexpected status: {status}")

class RegisterWidget(QtWidgets.QWidget):

	logged_in = QtCore.Signal()
	login_redir = QtCore.Signal()

	def __init__(self, *args, **kwargs):
		n = 2 # скейлинг логотипа
		super().__init__(*args, **kwargs)

		self._threads: set[RequestThread | WsThread] = set()
		self._conf = read_config()

		main_layout = QtWidgets.QHBoxLayout(self)

		form_container = QtWidgets.QWidget()
		form_layout = QtWidgets.QVBoxLayout(form_container)

		self.login_input = QtWidgets.QLineEdit(placeholderText = "Введите имя пользователя", text = self._conf.get("username", ""))

		self.password_input = QtWidgets.QLineEdit(placeholderText = "Введите пароль")
		self.password_input.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)

		self.password_input_check = QtWidgets.QLineEdit(placeholderText = "Повторите пароль")
		self.password_input_check.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)

		checkbox_container = QtWidgets.QWidget()
		checkbox_layout = QtWidgets.QHBoxLayout(checkbox_container)

		logo_container = QtWidgets.QWidget()
		logo_layout = QtWidgets.QHBoxLayout(logo_container)

		logo = QtSvgWidgets.QSvgWidget("static/logo.svg")
		logo.setMinimumSize(184 * n, 64 * n)
		logo.setFixedSize(184 * n, 64 * n)

		logo_layout.addWidget(logo, alignment = QtCore.Qt.AlignmentFlag.AlignCenter)

		see_password_checkbox = QtWidgets.QCheckBox()
		see_password_checkbox.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Minimum)
		see_password_checkbox.setStyleSheet("""
		    QCheckBox::indicator {
		        width: 28px;
		        height: 28px;
		        border: 2px solid #4a90e2;
		        border-radius: 6px;
		        background-color: #ffffff;
		    }
		    QCheckBox::indicator:checked {
		        background-color: #4a90e2;
		    }
		""")
		see_password_checkbox.checkStateChanged.connect(self.change_password_state)

		checkbox_info = QtWidgets.QLabel(checkbox_container, text = "Показывать вводимый пароль")

		checkbox_layout.addWidget(see_password_checkbox, 1)
		checkbox_layout.addWidget(checkbox_info, 19)

		login_button = QtWidgets.QPushButton("Регистрация")
		login_button.clicked.connect(self.send_reg_request)

		reg_button = QtWidgets.QPushButton("Вход")
		reg_button.pressed.connect(self.login_redir)

		self.additional_info = QtWidgets.QLabel("")

		form_layout.addWidget(logo_container)
		form_layout.addStretch()
		form_layout.addWidget(self.login_input)
		form_layout.addWidget(self.password_input)
		form_layout.addWidget(self.password_input_check)
		form_layout.addWidget(checkbox_container)
		form_layout.addWidget(login_button)
		form_layout.addWidget(self.additional_info, alignment = QtCore.Qt.AlignmentFlag.AlignCenter)
		form_layout.addWidget(reg_button)
		form_layout.addStretch()

		main_layout.addWidget(QtWidgets.QWidget(), 3)
		main_layout.addWidget(form_container, 4)
		main_layout.addWidget(QtWidgets.QWidget(), 3)

	@QtCore.Slot()
	def _on_thread_finished(self):
		t = self.sender()
		t.deleteLater()
		self._threads.discard(t)

	# Обертка для остановки потоков
	def finish_thread(self, thread: RequestThread | WsThread, threads: set):
		thread.stop()
		threads.discard(thread)


	@QtCore.Slot()
	def change_password_state(self, state: QtCore.Qt.CheckState):
		match state:
			case QtCore.Qt.CheckState.Checked:
				self.password_input.setEchoMode(QtWidgets.QLineEdit.EchoMode.Normal)
				self.password_input_check.setEchoMode(QtWidgets.QLineEdit.EchoMode.Normal)
			case QtCore.Qt.CheckState.Unchecked:
				self.password_input.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)
				self.password_input_check.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)


	@QtCore.Slot()
	def send_reg_request(self):
		if self.password_input.text() != self.password_input_check.text():
			self.additional_info.setText("Пароли не совпадают")
			return
		self._username = self.login_input.text().lower()
		password = self.password_input.text()
		req = RequestThread(self._username, "/register", "POST", body = {"username": self._username, "password": password})
		req.response.connect(self.process_response)
		req.error.connect(lambda e: logger.error(e))
		req.finished.connect(self._on_thread_finished)
		req.logged_in.connect(self.logged_in)
		self._threads.add(req)
		req.start()

	@QtCore.Slot()
	def log_in(self):
		self._conf["username"] = self.login_input.text().lower()
		write_config(self._conf, mode = "PERSIST")
		self.logged_in.emit()

	@QtCore.Slot()
	def process_response(self, data: object, status: int):
		logger.info(f"login info - {status}: {data}")
		match status:
			case 201:
				self.log_in()
			case 409:
				logger.warning("user already exists")
				self.additional_info.setText("Пользователь с таким именем уже существует.")
			case _:
				logger.error(f"Unexpected status: {status}")

class CreateChatWidget(QtWidgets.QDialog):

	update_chats = QtCore.Signal()

	def __init__(self, username: str, *args, **kwargs):
		super().__init__(*args, **kwargs)
		self.setFixedSize(800, 600)
		self.username = username

		main_layout = QtWidgets.QHBoxLayout(self)

		container = QtWidgets.QWidget()
		main_layout.addWidget(container)

		self.main_panel = QtWidgets.QVBoxLayout(container)

		self.button_container = QtWidgets.QWidget()
		button_panel = QtWidgets.QHBoxLayout(self.button_container)


		self.button_personal = QtWidgets.QPushButton("Личный")
		self.button_personal.setCheckable(True)

		self.button_group = QtWidgets.QPushButton("Групповой")
		self.button_group.setCheckable(True)

		self.chat_type_btn_group = QtWidgets.QButtonGroup()
		self.chat_type_btn_group.addButton(self.button_personal, 0)
		self.chat_type_btn_group.addButton(self.button_group, 1)
		self.chat_type_btn_group.idClicked.connect(self.change_grp_type)
		button_panel.addWidget(self.button_personal)
		button_panel.addWidget(self.button_group)

		send_button = QtWidgets.QPushButton("Создать")
		send_button.clicked.connect(self.send_request)

		self.main_panel.addStretch()
		self.main_panel.addWidget(self.button_container)
		self.user_id_input = QtWidgets.QLineEdit(placeholderText = "Введите id пользователя")
		self.main_panel.addWidget(self.user_id_input)
		self.main_panel.addWidget(send_button)
		self.main_panel.addStretch()

	@QtCore.Slot()
	def send_request(self):
		title = self.chat_title_input.text() if self.type == 1 else None
		to_user = self.user_id_input.text() if self.type == 2 else None
		req = RequestThread(self.username, "/create_chat", "POST", body = {"type": self.type, "title": title, "to_user": to_user})
		req.response.connect(self.process_response)
		req.run()

	@QtCore.Slot()
	def process_response(self, data: object, status: int):
		match status:
			case 201:
				self.update_chats.emit()
				self.close()
			case _:
				logger.warning(f"{status}: {data}")

	@QtCore.Slot()
	def change_grp_type(self, id: int):
		# self.main_panel.removeWidget(self.button_container)
		# self.main_panel.addWidget(self.button_container)
		match id:
			case 0: # личный
				self.main_panel.removeWidget(self.chat_title_input)
				self.create_personal_chat_butons()
				self.type = 2
			case 1: # Групповой
				self.main_panel.removeWidget(self.user_id_input)
				self.create_gruoup_chat_buttons()
				self.type = 1

	def create_personal_chat_butons(self):
		self.user_id_input = QtWidgets.QLineEdit(placeholderText = "Введите id пользователя")
		self.main_panel.insertWidget(self.main_panel.count() - 2, self.user_id_input, 1)


	def create_gruoup_chat_buttons(self):
		self.chat_title_input = QtWidgets.QLineEdit(placeholderText = "Введите название чата")
		self.main_panel.insertWidget(self.main_panel.count() - 2, self.chat_title_input, 1)

	def delete_last_widgets(self, number: int):
		for i in range(number):
			last_item = self.main_panel.itemAt(self.main_panel.count())
			if last_item is None:

				continue
			self.main_panel.removeItem(last_item)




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


class EnterHandleTextEdit(QtWidgets.QLineEdit):
	enter = QtCore.Signal()

	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)

	def keyPressEvent(self, e: QtGui.QKeyEvent, /) -> None:
		if e.key() in (QtGui.Qt.Key.Key_Return, QtGui.Qt.Key.Key_Enter):
			self.enter.emit()
			e.ignore()
		else:
			super().keyPressEvent(e)


class MainWindow(QtWidgets.QStackedWidget):

	close_requested = QtCore.Signal()

	def __init__(self):

		super().__init__()

		self.setWindowTitle("Min")
		self.setWindowIcon(get_icon("./static/icon.svg"))

		self.login_widget = LoginWidget()
		self.reg_widget = RegisterWidget()
		self.main_widget = MainMenu()

		self.main_widget.update_title.connect(lambda username, id: logger.info(id, username))

		self.main_widget.login_needed.connect(self.show_login_widget)

		self.login_widget.logged_in.connect(self.show_main_widget)
		self.login_widget.reg_redir.connect(self.show_reg_widget)

		self.reg_widget.logged_in.connect(self.show_main_widget)
		self.reg_widget.login_redir.connect(self.show_login_widget)

		self.addWidget(self.main_widget)
		self.addWidget(self.login_widget)
		self.addWidget(self.reg_widget)

	# Обертка для остановки потоков
	def finish_threads(self, threads: set):
		for th in list(threads):
			try:
				th.stop()
				threads.discard(th)
			except AttributeError:
				pass


	@QtCore.Slot()
	def show_login_widget(self):

		self.addWidget(self.login_widget)

		self.finish_threads(self.main_widget._threads)
		self.finish_threads(self.reg_widget._threads)

		self.setCurrentWidget(self.login_widget)

		# self.login_widget.deleteLater()

	@QtCore.Slot()
	def show_main_widget(self):

		self.addWidget(self.main_widget)

		self.finish_threads(self.main_widget._threads)
		self.finish_threads(self.reg_widget._threads)

		self.setCurrentWidget(self.main_widget)

		clear_layout(self.main_widget.select_panel)
		self.main_widget.update_chats_list()

		# self.main_widget.deleteLater()

	@QtCore.Slot()
	def show_reg_widget(self):

		self.addWidget(self.reg_widget)

		self.finish_threads(self.main_widget._threads)
		self.finish_threads(self.login_widget._threads)

		self.setCurrentWidget(self.reg_widget)

		# self.reg_widget.deleteLater()

	def closeEvent(self, event: QtGui.QCloseEvent, /) -> None:
		self.finish_threads(self.main_widget._threads)
		self.finish_threads(self.main_widget._threads)
		return super().closeEvent(event)



logging.basicConfig(
		level=logging.DEBUG,
   		format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    	datefmt="%H:%M:%S",
		stream = sys.stdout
	)

logger = logging.getLogger(__name__)

if __name__ == '__main__':

	app = QtWidgets.QApplication()
	app.setStyleSheet("""
		# QWidget {
		# 	border: 1px solid red;
		# 	font-size: 16px
		# }
		QLineEdit {
			border: 1px solid gray;
			border-radius: 6px;
		}
		""")

	main_window = MainWindow()

	main_window.show()

	sys.exit(app.exec())
