import base64
import hashlib
import json
import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.orm import Session

from app.config import settings
from app.models.google_connection import GoogleConnection
from app.models.google_oauth_state import GoogleOAuthState
from app.services.media_url import MAX_VIDEO_BYTES, has_video_header
from app.services.subtitles import parse_subtitles

GOOGLE_SCOPES = (
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/youtube.force-ssl",
)
GOOGLE_AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
GOOGLE_DRIVE_API = "https://www.googleapis.com/drive/v3"
GOOGLE_YOUTUBE_API = "https://www.googleapis.com/youtube/v3"
_DRIVE_FILE_ID = re.compile(r"^[A-Za-z0-9_-]{10,256}$")
_DRIVE_RESOURCE_KEY = re.compile(r"^[A-Za-z0-9_-]{1,256}$")
_SUPPORTED_DRIVE_MIME_TYPES = {"video/mp4", "video/webm"}


class GoogleIntegrationError(Exception):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


def _fernet() -> Fernet:
    if not settings.google_token_encryption_key:
        raise GoogleIntegrationError(
            "Google integration is not configured on the server.", 503
        )
    try:
        return Fernet(settings.google_token_encryption_key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as exc:
        raise GoogleIntegrationError(
            "Google token encryption is not configured correctly.", 503
        ) from exc


def google_oauth_configured() -> bool:
    return bool(
        settings.google_client_id
        and settings.google_client_secret
        and settings.google_oauth_redirect_uri
        and settings.google_token_encryption_key
    )


def start_google_oauth(db: Session, user_id: int) -> str:
    if not google_oauth_configured():
        raise GoogleIntegrationError(
            "Google integration is not configured on the server.", 503
        )
    _fernet()

    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(
        hashlib.sha256(verifier.encode("ascii")).digest()
    ).rstrip(b"=").decode("ascii")
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    db.query(GoogleOAuthState).filter(
        GoogleOAuthState.expires_at <= now
    ).delete(synchronize_session=False)
    db.add(
        GoogleOAuthState(
            state_hash=hashlib.sha256(state.encode("ascii")).hexdigest(),
            code_verifier=verifier,
            user_id=user_id,
            expires_at=now + timedelta(minutes=10),
        )
    )
    db.commit()
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_oauth_redirect_uri,
        "response_type": "code",
        "scope": " ".join(GOOGLE_SCOPES),
        "state": state,
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    return f"{GOOGLE_AUTH_ENDPOINT}?{urlencode(params)}"


async def finish_google_oauth(
    db: Session,
    user_id: int,
    state: str,
    code: str,
) -> None:
    if not state or len(state) > 256 or not code or len(code) > 4096:
        raise GoogleIntegrationError("Google authorization response is invalid.", 400)
    state_hash = hashlib.sha256(state.encode("utf-8")).hexdigest()
    oauth_state = (
        db.query(GoogleOAuthState)
        .filter(
            GoogleOAuthState.state_hash == state_hash,
            GoogleOAuthState.user_id == user_id,
        )
        .first()
    )
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    if oauth_state is None or oauth_state.expires_at <= now:
        if oauth_state is not None:
            db.delete(oauth_state)
            db.commit()
        raise GoogleIntegrationError(
            "Google sign-in expired or did not match this account. Please try again.",
            400,
        )

    verifier = oauth_state.code_verifier
    db.delete(oauth_state)
    db.commit()

    payload = {
        "code": code,
        "client_id": settings.google_client_id,
        "client_secret": settings.google_client_secret,
        "redirect_uri": settings.google_oauth_redirect_uri,
        "grant_type": "authorization_code",
        "code_verifier": verifier,
    }
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(GOOGLE_TOKEN_ENDPOINT, data=payload)
    except httpx.HTTPError as exc:
        raise GoogleIntegrationError(
            "Could not contact Google to complete sign-in.", 502
        ) from exc

    if response.status_code != 200:
        raise GoogleIntegrationError(
            "Google sign-in failed. Check the OAuth client and redirect URI, then try again.",
            502,
        )
    try:
        token_data = response.json()
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise GoogleIntegrationError(
            "Google returned an invalid sign-in response.", 502
        ) from exc
    if not isinstance(token_data, dict):
        raise GoogleIntegrationError(
            "Google returned an invalid sign-in response.", 502
        )
    granted_scopes = token_data.get("scope")
    if isinstance(granted_scopes, str) and not set(GOOGLE_SCOPES).issubset(
        granted_scopes.split()
    ):
        raise GoogleIntegrationError(
            "Google did not grant the Drive and YouTube permissions required by this feature.",
            403,
        )

    refresh_token = token_data.get("refresh_token")
    if not isinstance(refresh_token, str) or not refresh_token:
        raise GoogleIntegrationError(
            "Google did not provide offline access. Reconnect and approve access.",
            502,
        )
    encrypted_token = _fernet().encrypt(refresh_token.encode("utf-8")).decode("ascii")
    connection = (
        db.query(GoogleConnection)
        .filter(GoogleConnection.user_id == user_id)
        .first()
    )
    if connection is None:
        connection = GoogleConnection(
            user_id=user_id,
            refresh_token_encrypted=encrypted_token,
        )
        db.add(connection)
    else:
        connection.refresh_token_encrypted = encrypted_token
    db.commit()


async def get_google_access_token(db: Session, user_id: int) -> str:
    connection = (
        db.query(GoogleConnection)
        .filter(GoogleConnection.user_id == user_id)
        .first()
    )
    if connection is None:
        raise GoogleIntegrationError(
            "Connect a Google account to access this Drive file.", 409
        )
    try:
        refresh_token = _fernet().decrypt(
            connection.refresh_token_encrypted.encode("ascii")
        ).decode("utf-8")
    except (InvalidToken, UnicodeEncodeError, UnicodeDecodeError) as exc:
        raise GoogleIntegrationError(
            "The saved Google connection cannot be read. Please reconnect Google.",
            500,
        ) from exc

    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.post(
                GOOGLE_TOKEN_ENDPOINT,
                data={
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
            )
    except httpx.HTTPError as exc:
        raise GoogleIntegrationError(
            "Could not contact Google to refresh your connection.", 502
        ) from exc
    if response.status_code != 200:
        raise GoogleIntegrationError(
            "Your Google connection expired. Reconnect Google and try again.", 409
        )
    try:
        token_data = response.json()
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise GoogleIntegrationError(
            "Google returned an invalid token response.", 502
        ) from exc
    if not isinstance(token_data, dict):
        raise GoogleIntegrationError(
            "Google returned an invalid token response.", 502
        )
    access_token = token_data.get("access_token")
    if not isinstance(access_token, str) or not access_token:
        raise GoogleIntegrationError(
            "Google returned an invalid token response.", 502
        )
    return access_token


def extract_drive_file_id(value: str) -> str | None:
    try:
        parsed = urlsplit(value.strip())
        port = parsed.port
    except (AttributeError, ValueError) as exc:
        raise GoogleIntegrationError("Enter a valid Google Drive link.", 422) from exc

    host = (parsed.hostname or "").lower().rstrip(".")
    if host not in {"drive.google.com", "docs.google.com"}:
        return None
    if (
        parsed.scheme.lower() != "https"
        or port not in (None, 443)
        or parsed.username
        or parsed.password
    ):
        raise GoogleIntegrationError(
            "Google Drive links must use HTTPS on the standard port.", 422
        )

    parts = [part for part in parsed.path.split("/") if part]
    file_id = ""
    if len(parts) >= 3 and parts[0] == "file" and parts[1] == "d":
        file_id = parts[2]
    elif parts and parts[0] in {"open", "uc"}:
        file_id = parse_qs(parsed.query).get("id", [""])[0]
    if not _DRIVE_FILE_ID.fullmatch(file_id):
        raise GoogleIntegrationError(
            "Use a Google Drive link to a single video file.", 422
        )
    return file_id


def extract_drive_resource_key(value: str) -> str | None:
    try:
        parsed = urlsplit(value.strip())
    except (AttributeError, ValueError) as exc:
        raise GoogleIntegrationError("Enter a valid Google Drive link.", 422) from exc
    if (parsed.hostname or "").lower().rstrip(".") not in {
        "drive.google.com",
        "docs.google.com",
    }:
        return None
    resource_key = parse_qs(parsed.query).get("resourcekey", [""])[0]
    if not resource_key:
        return None
    if not _DRIVE_RESOURCE_KEY.fullmatch(resource_key):
        raise GoogleIntegrationError("The Google Drive resource key is invalid.", 422)
    return resource_key


async def download_drive_video(
    file_id: str,
    access_token: str,
    destination: Path,
    resource_key: str | None = None,
) -> Path:
    if not _DRIVE_FILE_ID.fullmatch(file_id):
        raise GoogleIntegrationError("The Google Drive file ID is invalid.", 422)

    headers = {"Authorization": f"Bearer {access_token}"}
    if resource_key:
        if not _DRIVE_RESOURCE_KEY.fullmatch(resource_key):
            raise GoogleIntegrationError(
                "The Google Drive resource key is invalid.", 422
            )
        headers["X-Goog-Drive-Resource-Keys"] = f"{file_id}/{resource_key}"
    metadata_url = f"{GOOGLE_DRIVE_API}/files/{file_id}"
    media_url = f"{metadata_url}?alt=media"
    try:
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            metadata_response = await client.get(
                metadata_url,
                headers=headers,
                params={
                    "fields": "id,name,mimeType,size,capabilities(canDownload)"
                },
            )
            if metadata_response.status_code != 200:
                raise GoogleIntegrationError(
                    "Google Drive could not provide this file. Check its permissions.",
                    422,
                )
            try:
                metadata = metadata_response.json()
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                raise GoogleIntegrationError(
                    "Google Drive returned invalid file metadata.", 502
                ) from exc
            if not isinstance(metadata, dict):
                raise GoogleIntegrationError(
                    "Google Drive returned invalid file metadata.", 502
                )
            if not metadata.get("capabilities", {}).get("canDownload", False):
                raise GoogleIntegrationError(
                    "This Google Drive video is not available for download.", 403
                )
            if metadata.get("mimeType") not in _SUPPORTED_DRIVE_MIME_TYPES:
                raise GoogleIntegrationError(
                    "Google Drive imports currently support MP4 and WebM video files.",
                    415,
                )
            try:
                declared_size = int(metadata.get("size", "0"))
            except (TypeError, ValueError) as exc:
                raise GoogleIntegrationError(
                    "Google Drive returned invalid file metadata.", 502
                ) from exc
            if declared_size > MAX_VIDEO_BYTES:
                raise GoogleIntegrationError(
                    "The Google Drive video exceeds the 500 MB limit.", 413
                )

            destination.mkdir(parents=True, exist_ok=True)
            suffix = ".webm" if metadata["mimeType"] == "video/webm" else ".mp4"
            video_path = destination / f"drive-video{suffix}"
            temporary_path = video_path.with_suffix(video_path.suffix + ".part")
            total_bytes = 0
            try:
                async with client.stream("GET", media_url, headers=headers) as response:
                    if response.status_code != 200:
                        raise GoogleIntegrationError(
                            "Google Drive could not download this video.", 502
                        )
                    host = response.url.host or ""
                    if host != "www.googleapis.com" and not host.endswith(
                        ".googleusercontent.com"
                    ):
                        raise GoogleIntegrationError(
                            "Google Drive returned an unexpected download host.", 502
                        )
                    with temporary_path.open("wb") as output:
                        async for chunk in response.aiter_bytes(64 * 1024):
                            total_bytes += len(chunk)
                            if total_bytes > MAX_VIDEO_BYTES:
                                raise GoogleIntegrationError(
                                    "The Google Drive video exceeds the 500 MB limit.",
                                    413,
                                )
                            output.write(chunk)
                if not has_video_header(temporary_path, suffix):
                    raise GoogleIntegrationError(
                        "The Google Drive file is not a valid MP4 or WebM video.",
                        415,
                    )
                temporary_path.replace(video_path)
            finally:
                if temporary_path.exists():
                    temporary_path.unlink()
    except GoogleIntegrationError:
        raise
    except httpx.HTTPError as exc:
        raise GoogleIntegrationError(
            "Could not download the video from Google Drive.", 502
        ) from exc

    return video_path


async def get_youtube_captions(
    video_id: str,
    access_token: str,
) -> list[dict] | None:
    headers = {"Authorization": f"Bearer {access_token}"}
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get(
                f"{GOOGLE_YOUTUBE_API}/captions",
                headers=headers,
                params={"part": "id,snippet", "videoId": video_id},
            )
            if response.status_code == 403:
                return None
            if response.status_code != 200:
                raise GoogleIntegrationError(
                    "YouTube could not list captions for this video.", 502
                )
            try:
                caption_data = response.json()
            except (json.JSONDecodeError, UnicodeDecodeError) as exc:
                raise GoogleIntegrationError(
                    "YouTube returned invalid caption metadata.", 502
                ) from exc
            if not isinstance(caption_data, dict):
                raise GoogleIntegrationError(
                    "YouTube returned invalid caption metadata.", 502
                )
            tracks = caption_data.get("items", [])
            if not tracks:
                return None
            caption_id = tracks[0].get("id")
            if not caption_id:
                return None
            caption_response = await client.get(
                f"{GOOGLE_YOUTUBE_API}/captions/{caption_id}",
                headers=headers,
                params={"tfmt": "vtt"},
            )
            if caption_response.status_code == 403:
                return None
            if caption_response.status_code != 200:
                raise GoogleIntegrationError(
                    "YouTube captions could not be downloaded.", 502
                )
    except GoogleIntegrationError:
        raise
    except httpx.HTTPError as exc:
        raise GoogleIntegrationError(
            "Could not contact YouTube to retrieve captions.", 502
        ) from exc

    try:
        return parse_subtitles("captions.vtt", caption_response.content)
    except ValueError:
        return None
