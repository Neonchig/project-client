import json
from pathlib import Path
from typing import Any


def read_config(conf_path: Path | str) -> dict[str, Any]:
	with open(conf_path) as file:
		config_raw = file.read()
		config_json = json.loads(config_raw)
		return config_json

def write_config(conf: dict[str, Any], conf_path: Path | str):
	with open(conf_path) as file:
		config_raw = json.dumps(conf)
		file.write(config_raw)
