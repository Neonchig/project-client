import argparse
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any

logging.basicConfig(
		level=logging.WARNING,
   		format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    	datefmt="%H:%M:%S",
		stream = sys.stdout
	)

logger = logging.getLogger(__name__)

def read_config() -> dict[str, Any]:

	conf_path = os.environ.get("msg-cnf-path")

	if conf_path is None:
		parser = argparse.ArgumentParser(add_help = False)
		parser.add_argument("-p", "--path", dest = "path", default = "./config.json")
		args = parser.parse_known_args()[0]
		conf_path = args.path

	if os.path.isfile(conf_path):
		with open(conf_path) as file:
			config_raw = file.read()
			config_json: dict = json.loads(config_raw)
			# проверка на корректность конфига
			if {"base-host", "ws-port", "api-port", "username", "ssl"} != set(config_json.keys()):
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


def write_config(conf: dict[str, Any], conf_path: str | None = None):
	if conf_path is None:
		parser = argparse.ArgumentParser(add_help = False)
		parser.add_argument("-p", "--path", dest = "path", default = "./config.json")
		args = parser.parse_known_args()[0]
		config_path = args.path

	else:
		config_path = conf_path

	with open(config_path, "w+") as file:
		logger.info(f"Writing config to {config_path}")
		config_raw = json.dumps(conf)
		file.write(config_raw)
