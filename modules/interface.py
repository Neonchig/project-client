import asyncio
import json
import aiohttp
import datetime
from functools import partial
import logging
import sys
import qasync

from PySide6 import QtCore, QtWidgets, QtGui


class MyWidget(QtWidgets.QWidget):

	# # #################
	# # # Инициализация #
	# # #################

	def __init__(self):
		super().__init__()

		# Зона переменных
		self.hide_menu_threshold = 400
		self.message_max_width = 320


		# Зона определения основного лейаута
		self.main_layout = QtWidgets.QHBoxLayout(self)
		self.main_layout.setContentsMargins(0, 0, 0, 0)
		self.main_layout.setSpacing(0)


		# Зона определения лейаута с меню выбора
		select_container = QtWidgets.QWidget()
		select_panel = QtWidgets.QVBoxLayout(select_container)
		select_panel.setContentsMargins(0, 0, 0, 0)
		select_panel.setSpacing(0)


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




		# Зона определения временных виджетов
		# TODO: Заменить на реальное взаимодействие через метод
		buttons = []
		for i in range(50):
			button = QtWidgets.QPushButton(f"Button {i}")
			button.setProperty("chat_id", f"chat{i}")
			button.setProperty("id", i)
			button.clicked.connect(partial(self.on_button_clicked, widget = button))
			buttons.append(button)



		# Зона определения основный частей приложения
		info_panel = QtWidgets.QLabel("TEST TEXT")
		info_panel.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
		info_panel.setMaximumHeight(50)
		info_panel.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
		info_panel.setStyleSheet("background-color: #1E1E2E;")

		content_container = QtWidgets.QWidget(styleSheet= "border: 1px solid green;")
		content_container.setSizePolicy(QtWidgets.QSizePolicy.Policy.Expanding, QtWidgets.QSizePolicy.Policy.Expanding)
		content_panel = QtWidgets.QVBoxLayout(content_container)

		self.messages = Message(""""But ye gotta know *where* ye're just gonna rush in. Ye cannae just rush in *anywhere*. It looks bad, havin' to rush oout again straight awa'.""", 'Neonchig', 1792301383)
		self.messages.setMaximumWidth(self.message_max_width)
		content_panel.addWidget(self.messages)
		content_panel.addStretch()


		# Вставка всех кнопок в лейаут выбора
		# TODO: переписать на отдельный метод
		for i in buttons:
			i.setFixedHeight(80)
			i.setSizePolicy(QtWidgets.QSizePolicy.Policy.Minimum, QtWidgets.QSizePolicy.Policy.Expanding)
			select_panel.addWidget(i)
		select_panel.addStretch()


		self.meta_panel.addWidget(info_panel)
		self.meta_panel.addWidget(content_container)

		# QtCore.QTimer.singleShot(1, self.start)



	# # ##########
	# # # Ивенты #
	# # ##########

	def resizeEvent(self, event: QtGui.QResizeEvent, /) -> None:
		self.update_select_panel_width(event.size().width())
		self.messages.setMaximumWidth(self.message_max_width)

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
	def on_button_clicked(self, widget: QtWidgets.QAbstractButton):
		...

	# # #####################
	# # # Кастомные функции #
	# # #####################

	async def get_messages(self):
		try:
			async with aiohttp.ClientSession() as session:
				req = await session.get("http://localhost:80/messages.json")
				response = await req.content.read()
				return response
		except asyncio.CancelledError:
			pass
		except Exception as e:
			print(e.args)

	def update_content(self, new_content):
		...


	def update_select_panel_width(self, width: int):
		if width > self.hide_menu_threshold and self.scroll_area.isVisible():
			self.message_max_width = round(width * 0.33)
			self.scroll_area.setMaximumWidth(round(width * 0.33))
		elif width > self.hide_menu_threshold and not(self.scroll_area.isVisible()):
			self.scroll_area.setVisible(True)
		elif width < self.hide_menu_threshold:
			self.message_max_width = round(width * 0.5)
			self.scroll_area.setVisible(False)

	def update_hide_menu_threshold(self, width: int):
		self.hide_menu_threshold = round(width * 0.5)
		logger.debug(f"Updated hide_menu_threshold. New value: {round(width * 0.5)}")

class Message(QtWidgets.QWidget):
	def __init__(self, text: str = "", sender: str = "", sent_at: int = 0):
		super().__init__()
		self.main_layout = QtWidgets.QHBoxLayout(self)
		self.main_container = QtWidgets.QWidget()
		self.main_layout.addWidget(self.main_container)
		self.main = QtWidgets.QVBoxLayout(self.main_container)
		self.main_container.setStyleSheet("border-radius: 12px; background: #1E1E2E")

		sender_info = QtWidgets.QLabel(sender, alignment = QtCore.Qt.AlignmentFlag.AlignLeft)
		sender_info.setStyleSheet("font-size: 16px")

		message = QtWidgets.QLabel(text)
		message.setContentsMargins(1, 1, 1, 1)
		message.setWordWrap(True)
		message.setStyleSheet("font-size: 12px")

		sent_at_info = QtWidgets.QLabel(str(datetime.datetime.fromtimestamp(sent_at).strftime("%H:%M")))
		sent_at_info.setAlignment(QtCore.Qt.AlignmentFlag.AlignRight)
		sent_at_info.setStyleSheet("font-size: 10px;")

		self.main.addWidget(sender_info)
		self.main.addWidget(message)
		self.main.addWidget(sent_at_info)






if __name__ == '__main__':

	logging.basicConfig(
		level=logging.DEBUG,
    	format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
     	datefmt="%H:%M:%S",
		stream = sys.stdout
	)
	logger = logging.getLogger(__name__)

	app = QtWidgets.QApplication(sys.argv)
	app.setStyleSheet("QWidget { border: 1px solid red; font-size: 16px }")
	loop = qasync.QEventLoop(app)
	asyncio.set_event_loop(loop)

	widget = MyWidget()
	widget.resize(app.primaryScreen().size())
	widget.show()

	logger.info("App started")
	with loop:
		loop.run_forever()
