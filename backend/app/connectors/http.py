"""One place to create HTTP clients so tests can swap in httpx.MockTransport."""
import httpx

_factory = lambda: httpx.Client(timeout=httpx.Timeout(30.0, connect=10.0), follow_redirects=False)  # noqa: E731


def new_client() -> httpx.Client:
    return _factory()


def set_factory(f) -> None:  # used by tests
    global _factory
    _factory = f
