"""
auth.py
-------
Handles authentication with the Copernicus Data Space Ecosystem (CDSE).

Two auth flows:
  1. OAuth2 token  — used for OData search & download API calls
  2. S3 credentials — used for direct band-level access via s3fs
"""

import os
import requests
from dotenv import load_dotenv

load_dotenv()

# ------------------------------------------------------------------
# Constants
# ------------------------------------------------------------------
TOKEN_URL = (
    "https://identity.dataspace.copernicus.eu"
    "/auth/realms/CDSE/protocol/openid-connect/token"
)
S3_ENDPOINT = "https://eodata.dataspace.copernicus.eu"
S3_CREDENTIALS_URL = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"


# ------------------------------------------------------------------
# OAuth2 token
# ------------------------------------------------------------------
def get_access_token(username: str = None, password: str = None) -> str:
    """
    Exchange CDSE username + password for a short-lived OAuth2 access token.

    Credentials are read from environment variables by default:
        CDSE_USERNAME
        CDSE_PASSWORD

    Parameters
    ----------
    username : str, optional
        Override env var CDSE_USERNAME.
    password : str, optional
        Override env var CDSE_PASSWORD.

    Returns
    -------
    str
        Bearer token string.

    Raises
    ------
    ValueError
        If credentials are missing.
    RuntimeError
        If the token request fails.
    """
    username = username or os.getenv("CDSE_USERNAME")
    password = password or os.getenv("CDSE_PASSWORD")

    if not username or not password:
        raise ValueError(
            "CDSE credentials not found.\n"
            "Set CDSE_USERNAME and CDSE_PASSWORD in your .env file "
            "or pass them directly to get_access_token()."
        )

    payload = {
        "client_id": "cdse-public",
        "grant_type": "password",
        "username": username,
        "password": password,
    }

    response = requests.post(TOKEN_URL, data=payload, timeout=30)

    if response.status_code != 200:
        raise RuntimeError(
            f"Token request failed [{response.status_code}]: {response.text}"
        )

    token = response.json().get("access_token")
    if not token:
        raise RuntimeError("Access token missing from response.")

    return token


# ------------------------------------------------------------------
# S3 filesystem (for direct band-level access)
# ------------------------------------------------------------------
def get_s3_filesystem(s3_access_key: str = None, s3_secret_key: str = None):
    """
    Build an authenticated s3fs filesystem pointing at CDSE object storage.

    S3 credentials are separate from your CDSE login — generate them at:
    https://dataspace.copernicus.eu/ → User Settings → S3 Credentials

    Credentials can also be set via:
        CDSE_S3_ACCESS_KEY
        CDSE_S3_SECRET_KEY

    Parameters
    ----------
    s3_access_key : str, optional
    s3_secret_key : str, optional

    Returns
    -------
    s3fs.S3FileSystem
    """
    import s3fs

    key = s3_access_key or os.getenv("CDSE_S3_ACCESS_KEY")
    secret = s3_secret_key or os.getenv("CDSE_S3_SECRET_KEY")

    if not key or not secret:
        raise ValueError(
            "S3 credentials not found.\n"
            "Generate them at dataspace.copernicus.eu → User Settings → S3 Credentials.\n"
            "Then set CDSE_S3_ACCESS_KEY and CDSE_S3_SECRET_KEY in your .env file."
        )

    return s3fs.S3FileSystem(
        anon=False,
        key=key,
        secret=secret,
        endpoint_url=S3_ENDPOINT,
        client_kwargs={"endpoint_url": S3_ENDPOINT},
    )
