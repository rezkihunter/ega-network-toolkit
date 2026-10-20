import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

TIMEOUT = 15
USER_AGENT = "ega-toolkit/1.0"


def check_url(url, timeout=TIMEOUT):
    """Return a dict with status, final_url, elapsed, server, content_type, error."""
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
        return {
            "status": error.code,
            "final_url": error.geturl(),
            "elapsed": time.perf_counter() - start,
            "server": error.headers.get("Server") if error.headers else None,
            "content_type": error.headers.get("Content-Type") if error.headers else None,
            "error": None,
        }
    except (URLError, OSError) as error:
        return {
            "status": None,
            "final_url": url,
            "elapsed": time.perf_counter() - start,
            "server": None,
            "content_type": None,
            "error": str(error),
        }
