import argparse
import logging
import os
import sys
import tempfile


from PySide6 import QtCore, QtWidgets

from modules.config import read_config, write_config
from modules.interface import MainWindow

logging.basicConfig(
		level=logging.DEBUG,
   		format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    	datefmt="%H:%M:%S",
		stream = sys.stdout
	)

logger = logging.getLogger(__name__)


if __name__ == '__main__':

	# Парсинг аргументов
	parser = argparse.ArgumentParser()

	parser.add_argument("-d", "--debug", dest = "debug", help = "Режим отладки", action = "store_true")
	parser.add_argument("-p", "--path", dest = "path", help = "Путь к конфигурационному файлу", default = "./config.json")
	parser.add_argument("--api-port", dest = "a_p", help = "Порт API на сервере. Переопределяет конфигурацию")
	parser.add_argument("--ws-port", dest = "w_p", help = "Порт WebSocket на сервере. Переопределяет конфигурацию")
	parser.add_argument("--base-host", dest = "host", help = "IP-адрес сервера. Переопределяет конфигурацию")
	parser.add_argument("--ssl", dest = "ssl", help = "Есть ли у сервера SSL-сертификат? Переопределяет конфигурацию")
	args = parser.parse_known_args()[0]

	conf_path = args.path
	config = read_config(conf_path)

	app = QtWidgets.QApplication()

	if args.debug:
		app.setStyleSheet("QWidget { border: 1px solid red; font-size: 16px }")
		logger.setLevel(logging.DEBUG)

	tmp_conf_path = tempfile.mkstemp(prefix = "prj-mes", suffix = ".json")[1]

	if not(args.a_p is None):
		config["api-port"] = args.a_p

	if not(args.w_p is None):
		config["ws-port"] = args.w_p

	if not(args.host is None):
		config["base-host"] = args.host

	if not(args.ssl is None):
		config["ssl"] = args.ssl

	config["debug"] = args.debug

	write_config(config, tmp_conf_path)

	os.environ["msg-cnf-path"] = tmp_conf_path

	widget = MainWindow()
	widget.resize(app.primaryScreen().size())
	widget.show()
	logger.info("App started")

	code = app.exec()

	os.remove(tmp_conf_path)

	sys.exit(code)

@QtCore.Slot()
def close_app(app: QtWidgets.QApplication):
	app.quit()
