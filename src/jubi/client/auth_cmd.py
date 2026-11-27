import click
from requests import ConnectionError, Response
from jubi.client import controller

SERVER_UNREACHABLE = "[ERROR] Could not connect to the server. Please try again later."


def _error_message(res: Response) -> str:
    """Pull a readable error out of a failed API response."""
    try:
        body = res.json()
    except ValueError:
        return res.text or res.reason
    if isinstance(body, dict):
        return str(body.get("detail") or body.get("message") or res.reason)
    return res.reason


@click.command(name="login", help="Generate a new API key and add user")
@click.argument("username", help="Username")
def login(username: str):
    pass
