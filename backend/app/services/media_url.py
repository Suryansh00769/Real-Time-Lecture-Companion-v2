import http.client
import ipaddress
import socket
import ssl
import time
from pathlib import Path
from urllib.parse import parse_qs, urljoin, urlsplit, urlunsplit


MAX_VIDEO_BYTES = 500 * 1024 * 1024
MAX_REDIRECTS = 5
REQUEST_TIMEOUT_SECONDS = 20
MAX_DOWNLOAD_SECONDS = 600
CHUNK_SIZE = 64 * 1024
IPV6_TRANSLATION_NETWORKS = (
    ipaddress.ip_network("64:ff9b::/96"),
    ipaddress.ip_network("64:ff9b:1::/48"),
)


class MediaLinkError(ValueError):
    status_code = 422


class MediaTooLargeError(MediaLinkError):
    status_code = 413


class MediaDownloadError(RuntimeError):
    status_code = 502


def extract_youtube_video_id(value: str) -> str | None:
    if not value or len(value) > 2048:
        raise MediaLinkError("Enter a valid YouTube video link.")
    try:
        parsed = urlsplit(value.strip())
        port = parsed.port
    except ValueError as exc:
        raise MediaLinkError("Enter a valid YouTube video link.") from exc

    host = (parsed.hostname or "").lower().rstrip(".")
    youtube_hosts = {
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "music.youtube.com",
        "youtu.be",
        "www.youtu.be",
        "youtube-nocookie.com",
        "www.youtube-nocookie.com",
    }
    if host not in youtube_hosts:
        return None
    if parsed.scheme.lower() != "https" or port not in (None, 443):
        raise MediaLinkError("YouTube links must use HTTPS on the standard port.")
    if parsed.username or parsed.password:
        raise MediaLinkError("YouTube links must not contain login credentials.")

    if host.endswith("youtu.be"):
        video_id = parsed.path.strip("/").split("/", 1)[0]
    else:
        video_id = ""
        if parsed.path.rstrip("/") == "/watch":
            video_id = parse_qs(parsed.query).get("v", [""])[0]
        else:
            parts = [part for part in parsed.path.split("/") if part]
            if len(parts) == 2 and parts[0] in {"embed", "shorts", "live"}:
                video_id = parts[1]

    if len(video_id) != 11 or any(
        character not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"
        for character in video_id
    ):
        raise MediaLinkError("Enter a valid YouTube video link.")
    return video_id


def _resolve_public_addresses(host: str, port: int):
    try:
        records = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise MediaLinkError("The video link host could not be resolved.") from exc

    addresses = []
    seen = set()
    for family, socktype, protocol, canonname, sockaddr in records:
        try:
            address = ipaddress.ip_address(sockaddr[0].split("%", 1)[0])
        except ValueError as exc:
            raise MediaLinkError("The video link host has an invalid address.") from exc
        if not address.is_global or (
            isinstance(address, ipaddress.IPv6Address)
            and (
                address.ipv4_mapped is not None
                or address.sixtofour is not None
                or address.teredo is not None
                or any(address in network for network in IPV6_TRANSLATION_NETWORKS)
            )
        ):
            raise MediaLinkError("The video link must resolve to a public address.")
        key = (family, sockaddr)
        if key not in seen:
            seen.add(key)
            addresses.append((family, sockaddr))

    if not addresses:
        raise MediaLinkError("The video link host has no public address.")
    return addresses


def _validated_video_url(value: str):
    value = value.strip() if value else ""
    if (
        not value
        or len(value) > 2048
        or any(char.isspace() or ord(char) < 32 for char in value)
    ):
        raise MediaLinkError("Enter a valid direct video file URL.")
    try:
        parsed = urlsplit(value)
        port = parsed.port
        host = parsed.hostname
    except ValueError as exc:
        raise MediaLinkError("Enter a valid direct video file URL.") from exc

    if (
        parsed.scheme.lower() != "https"
        or not host
        or parsed.username
        or parsed.password
        or port not in (None, 443)
    ):
        raise MediaLinkError("Video links must use HTTPS on the standard port.")

    try:
        host = host.rstrip(".").encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise MediaLinkError("The video link host is invalid.") from exc
    if host in {"localhost", "metadata.google.internal"} or host.endswith(
        (".localhost", ".local", ".internal")
    ):
        raise MediaLinkError("The video link must use a public host.")

    addresses = _resolve_public_addresses(host, 443)
    return parsed, host, addresses


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host: str, addresses, timeout: int):
        super().__init__(host, port=443, timeout=timeout, context=ssl.create_default_context())
        self.addresses = addresses

    def connect(self):
        last_error = None
        for family, sockaddr in self.addresses:
            raw_socket = socket.socket(family, socket.SOCK_STREAM)
            raw_socket.settimeout(self.timeout)
            try:
                raw_socket.connect(sockaddr)
                self.sock = self._context.wrap_socket(
                    raw_socket,
                    server_hostname=self.host,
                )
                return
            except OSError as exc:
                last_error = exc
                raw_socket.close()
        if last_error:
            raise last_error
        raise OSError("The video host could not be reached.")


def _media_suffix(content_type: str, url_path: str) -> str:
    media_type = content_type.split(";", 1)[0].strip().lower()
    if media_type in {"video/mp4", "application/mp4"}:
        return ".mp4"
    if media_type == "video/webm":
        return ".webm"
    suffix = Path(url_path).suffix.lower()
    if media_type == "application/octet-stream" and suffix in {".mp4", ".webm"}:
        return suffix
    raise MediaLinkError(
        "The URL must point directly to a public MP4 or WebM video file."
    )


def has_video_header(path: Path, suffix: str) -> bool:
    with path.open("rb") as media_file:
        header = media_file.read(32)
    if suffix == ".mp4":
        return b"ftyp" in header[4:16]
    return header.startswith(b"\x1a\x45\xdf\xa3")


def download_public_video(value: str, destination_directory: Path) -> Path:
    destination_directory = Path(destination_directory)
    destination_directory.mkdir(parents=True, exist_ok=True)
    destination = None
    current_url = value.strip()
    deadline = time.monotonic() + MAX_DOWNLOAD_SECONDS

    try:
        for redirect_count in range(MAX_REDIRECTS + 1):
            parsed, host, addresses = _validated_video_url(current_url)
            path = urlunsplit(("", "", parsed.path or "/", parsed.query, ""))
            connection = _PinnedHTTPSConnection(
                host,
                addresses,
                REQUEST_TIMEOUT_SECONDS,
            )
            try:
                connection.request(
                    "GET",
                    path,
                    headers={
                        "Accept": "video/mp4, video/webm, application/octet-stream",
                        "User-Agent": "LectureCompanion/1.0",
                        "Connection": "close",
                    },
                )
                response = connection.getresponse()
                if response.status in {301, 302, 303, 307, 308}:
                    location = response.getheader("Location")
                    if not location or redirect_count == MAX_REDIRECTS:
                        raise MediaLinkError("The video link has too many redirects.")
                    current_url = urljoin(current_url, location)
                    continue
                if response.status != 200:
                    raise MediaDownloadError(
                        f"The video host returned HTTP {response.status}."
                    )

                suffix = _media_suffix(
                    response.getheader("Content-Type", ""),
                    parsed.path,
                )
                content_length = response.getheader("Content-Length")
                if content_length:
                    try:
                        if int(content_length) > MAX_VIDEO_BYTES:
                            raise MediaTooLargeError(
                                "The linked video exceeds 500 MB."
                            )
                    except ValueError as exc:
                        raise MediaLinkError(
                            "The video host returned an invalid file size."
                        ) from exc

                destination = destination_directory / f"lecture{suffix}"
                byte_count = 0
                with destination.open("wb") as media_file:
                    while True:
                        if time.monotonic() > deadline:
                            raise MediaDownloadError("The video download timed out.")
                        chunk = response.read(CHUNK_SIZE)
                        if not chunk:
                            break
                        byte_count += len(chunk)
                        if byte_count > MAX_VIDEO_BYTES:
                            raise MediaTooLargeError(
                                "The linked video exceeds 500 MB."
                            )
                        media_file.write(chunk)

                if byte_count == 0 or not has_video_header(destination, suffix):
                    raise MediaLinkError(
                        "The URL response is not a valid MP4 or WebM video."
                    )
                return destination
            finally:
                connection.close()
        raise MediaLinkError("The video link has too many redirects.")
    except (MediaLinkError, MediaDownloadError):
        if destination and destination.exists():
            destination.unlink()
        raise
    except (OSError, http.client.HTTPException, ssl.SSLError) as exc:
        if destination and destination.exists():
            destination.unlink()
        raise MediaDownloadError("The video could not be downloaded.") from exc
