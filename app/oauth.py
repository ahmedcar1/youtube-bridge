from argparse import ArgumentParser
from getpass import getpass
from pathlib import Path
from threading import Lock
from urllib.parse import urlsplit

from google.auth.credentials import TokenState
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from dotenv import set_key

from .config import settings

AUTH_URI = "https://accounts.google.com/o/oauth2/auth"
TOKEN_URI = "https://oauth2.googleapis.com/token"
SCOPES = ["https://www.googleapis.com/auth/youtube.force-ssl"]
_token_lock = Lock()
_credentials = Credentials(
    token=None,
    refresh_token=settings.youtube_refresh_token.get_secret_value(),
    token_uri=TOKEN_URI,
    client_id=settings.youtube_client_id,
    client_secret=settings.youtube_client_secret.get_secret_value(),
    scopes=SCOPES,
)


def youtube_credentials() -> Credentials:
    with _token_lock:
        if _credentials.token_state != TokenState.FRESH:
            _credentials.refresh(Request())
        return Credentials(token=_credentials.token)


def authorize(save_env: bool = False) -> None:
    uri = urlsplit(settings.youtube_redirect_uri)
    if (
        uri.scheme != "http" or uri.hostname not in {"localhost", "127.0.0.1"}
        or not uri.port or uri.path != "/" or uri.query or uri.fragment
        or uri.netloc != f"{uri.hostname}:{uri.port}"
    ):
        raise SystemExit("Use a redirect URI such as http://localhost:8765/.")
    if not settings.youtube_client_id or not settings.youtube_client_secret.get_secret_value():
        raise SystemExit("Set YOUTUBE_CLIENT_ID and YOUTUBE_CLIENT_SECRET first.")

    flow = InstalledAppFlow.from_client_config(
        {"web": {
            "client_id": settings.youtube_client_id,
            "client_secret": settings.youtube_client_secret.get_secret_value(),
            "auth_uri": AUTH_URI,
            "token_uri": TOKEN_URI,
            "redirect_uris": [settings.youtube_redirect_uri],
        }},
        SCOPES,
        autogenerate_code_verifier=True,
    )
    token = flow.run_local_server(
        host=uri.hostname, port=uri.port, prompt="consent", timeout_seconds=300,
    ).refresh_token
    if not token:
        raise SystemExit("Google did not return a refresh token. Revoke the grant and try again.")
    if save_env:
        path = Path(".env")
        if not path.is_file():
            raise SystemExit("Run this command from the project directory with an existing .env.")
        set_key(str(path), "YOUTUBE_REFRESH_TOKEN", token)
        print("Saved YOUTUBE_REFRESH_TOKEN to .env.")
        return
    print(f"\nSet this secret as YOUTUBE_REFRESH_TOKEN:\n{token}")
    getpass("Press Enter when you have copied the token. ")


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--save-env", action="store_true", help="Save the refresh token to .env.")
    authorize(parser.parse_args().save_env)
