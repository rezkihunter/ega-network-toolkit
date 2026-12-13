import http.client
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

try:
    from network import __version__
except ImportError:  # pragma: no cover - direct module execution
    __version__ = "1.1.0"

TIMEOUT = 15
USER_AGENT = f"ega-network-toolkit/{__version__}"


def check_url(url, timeout=TIMEOUT):
    """Return a dict with status, final_url, elapsed, server, content_type, error.

    Never raises for bad URLs or malformed server responses: failures
    are reported in the ``error`` field instead.
    """
    request = Request(url, headers={"User-Agent": USER_AGENT})
    start = time.perf_counter()
    try:
        with urlopen(request, timeout=timeout) as response:
            return {
                "status": response.status,
                "final_url": response.geturl(),
                "elapsed": time.perf_counter() - start,
                "server": response.headers.get("Server"),
                "content_type": response.headers.get("Content-Type"),
                "error": None,
            }
    except HTTPError as error:
        headers = error.headers
        try:
            # On Python 3.9 geturl() raises KeyError when fp is None.
            final_url = error.geturl()
        except Exception:
            final_url = url
        return {
            "status": error.code,
            "final_url": final_url,
            "elapsed": time.perf_counter() - start,
            "server": headers.get("Server") if headers else None,
            "content_type": headers.get("Content-Type") if headers else None,
            "error": None,
        }
    except (URLError, OSError, ValueError, http.client.HTTPException) as error:
        return {
            "status": None,
            "final_url": url,
            "elapsed": time.perf_counter() - start,
            "server": None,
            "content_type": None,
            "error": str(error),
        }
