import keyring

def get_token(username: str):
	token = keyring.get_password("proj-messenger", username)
	if token is None:
		return ""
	return token

def get_refresh_token(username: str):
	token = keyring.get_password("proj-messenger", f"{username}-refresh")
	if token is None:
		return ""
	return token

def set_token(username: str, token: str):
	keyring.set_password("proj-messenger", username, token)

def set_refresh_token(username: str, refresh_token: str):
	keyring.set_password("proj-messenger", f"{username}-refresh", refresh_token)
