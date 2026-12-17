import argparse
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any, Literal

logging.basicConfig(
		level=logging.WARNING,
   		format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    	datefmt="%H:%M:%S",
		stream = sys.stdout
	)

logger = logging.getLogger(__name__)

def read_config(conf: str | None = None) -> dict[str, Any]:

	if conf is None:
		conf = os.environ.get("msg-cnf-path")
		if not(conf):
			parser = argparse.ArgumentParser(add_help = False)
			parser.add_argument("-p", "--path", dest = "path", default = "./config.json")
			args = parser.parse_known_args()[0]
			conf = args.path
			if conf is None:
				logger.error("config path not found")
				sys.exit(-1)

	conf_path = conf

	if os.path.isfile(conf_path):
		with open(conf_path) as file:
			config_raw = file.read()
			config_json: dict = json.loads(config_raw)
			# проверка на корректность конфига
			if {"base-host", "ws-port", "api-port", "username", "ssl"} != set(config_json.keys()) and {"base-host", "ws-port", "api-port", "username", "ssl", "debug"} != set(config_json.keys()):
				config_json = {"base-host": "192.168.1.143", "ws-port": 9801, "api-port": 7806, "username": "", "ssl": False}
				write_config(config_json, conf_path) # битые конфиги нам не нужны
			return config_json
	else:
		ch = input("Файл по переданному пути не существует. Создать новый? [y/N] ")
		if ch in {"Д", "д", "Y", "y"}:
			# Дефолтное значение
			config = {"base-host": "192.168.1.143", "ws-port": 9801, "api-port": 7806, "username": "", "ssl": False}
			write_config(config, conf_path)
			return config
		else:
			print("Aborted.")
			sys.exit('-1')


def write_config(conf: dict[str, Any], config_path: str | None = None, mode: Literal["SESSION", "PERSIST"] = "SESSION"):

	if config_path is None and mode == "SESSION":
		logger.info("using SESSION mode")
		config_path = os.environ.get("msg-cnf-path")

	elif config_path is None and mode == "PERSIST":
		logger.info("using PERSIST mode")
		parser = argparse.ArgumentParser(add_help = False)
		parser.add_argument("-p", "--path", dest = "path", default = "./config.json")
		args = parser.parse_known_args()[0]
		config_path = args.path

	else:
		logger.info("using CONFIG PATH")

	if config_path is None:
		logger.error("Config path not found")
		sys.exit(-1)

	with open(config_path, "w+") as file:
		logger.info(f"Writing config to {config_path}")
		config_raw = json.dumps(conf)
		file.write(config_raw)
