import asyncio
import sys
from getpass import getpass
from pathlib import Path

import aiohttp
import keyring
import os
from modules.config import read_config
from modules.interface import LoginApp, MainApp
from modules.api_requests import Authentication
from modules.websocket import WebsocketClient
from websockets.exceptions import InvalidStatus


async def join_socket(iteration: int, config: dict, ui_to_back: asyncio.Queue, back_to_ui: asyncio.Queue, headers: dict[str, str] | None = None):
	if not(headers): headers = {}
	try:
		match iteration:
			case 0:
				pass

			case 1:
				async with aiohttp.ClientSession() as session:
					username = config.get('username', '').lower()
					refresh_token = config.get('refresh')

					url = \
					f"{'https' if config.get('ssl') else 'http'}" + "://" + \
					str(config.get('server', 'localhost')) + ":" + \
					str(config.get('api-port', '8080'))

					updated = await Authentication(session, url).refresh(username, refresh_token)

				if updated.get('status') != 200:
					print(updated)
					print(refresh_token)
					return {'run_flag': True}

				headers['Authorization'] = f"Bearer {updated.get('bearer')}"

			case _:
				async with aiohttp.ClientSession() as session:
					await asyncio.to_thread(LoginApp(ui_to_back, back_to_ui).run)
					creds = await ui_to_back.get()
					username = creds.get('username', '')
					password = creds.get('password', '')
					await back_to_ui.put(creds)

					url = \
					f"{'https' if config.get('ssl') else 'http'}" + "://" +\
					str(config.get('server', 'localhost')) + ":" +\
					str(config.get('api-port', '8080'))

					updated = await Authentication(session, url).login(username, password)

					if updated.get('status') != 200:
						await back_to_ui.put({'type': 'int_test', 'data': updated})
						return {'run_flag': True}

					await back_to_ui.put({'type': 'int_test', 'data': 'Authorization done.'})
					headers['Authorization'] = f"Bearer {updated.get('bearer')}"

		ws_url = \
		f"{'wss' if config.get('ssl') else 'ws'}" + "://" + \
		str(config.get('server', 'localhost')) + ":" + \
		str(config.get('ws-port', '9801'))

		async with WebsocketClient(ws_url, headers) as session:
			tasks = [
				asyncio.create_task(session.sender(ui_to_back)),
				asyncio.create_task(session.reader(back_to_ui))
			]

			done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)

			for t in pending:
				t.cancel()
			for t in done:
				t.result()

			return {'status': 500, 'detail': 'Internal server error', 'run_flag': False}

	except EOFError:
		return {'status': 1000, 'detail': 'Closed by user', "run_flag": False}
	except InvalidStatus as e:
		return {'status': e.response.status_code, 'detail': e.response.body, "run_flag": True}


async def main(inp: asyncio.Queue, out: asyncio.Queue):
	# Важные переменные
	run_flag = True
	iteration = 0
	main_path = Path(os.path.abspath(__file__) + "/../config.json").resolve()

	# Работа с конфигом
	config = await read_config(main_path)
	username = config.get('username', '').lower()
	config['bearer'] = keyring.get_password('Messenger-JWT', username)
	config['refresh'] = keyring.get_password('Messenger-Refresh', username)

	# Основной запуск
	while run_flag:

		response = await join_socket(
			iteration = iteration,
			headers = {'Authorization': f'Bearer {config.get("bearer", "")}'},
			config = config,
			ui_to_back = inp, back_to_ui = out
		)

		run_flag = response.get('run_flag', run_flag)
		iteration += 1

if __name__ == '__main__':
	# Объясвление переменных
	ui_to_back = asyncio.Queue()
	back_to_ui = asyncio.Queue()
	tasks = set()
	loop = asyncio.new_event_loop()

	asyncio.run(back_to_ui.put({'type': 'int_test', 'data': 'Init complete'}))
	asyncio.run(main(ui_to_back, back_to_ui))
