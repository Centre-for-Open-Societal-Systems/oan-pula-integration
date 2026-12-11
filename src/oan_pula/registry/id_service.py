"""FR- and HH- ids, from the service the registry's own allocation worker calls."""
import httpx

PREFIXES = {"farmer": "FR-", "household": "HH-"}


class IdServiceError(Exception):
    pass


class IdService:
    def __init__(self, base_url: str, client: httpx.Client) -> None:
        self.base_url, self.client = base_url.rstrip("/"), client

    def allocate(self, kind: str) -> str:
        try:
            response = self.client.post(f"{self.base_url}/idgenerator/{kind}/id", timeout=30)
            response.raise_for_status()
            allocated = response.json().get("response", {}).get("id")
        except (httpx.HTTPError, ValueError) as error:
            raise IdServiceError(type(error).__name__) from None
        if not allocated:
            raise IdServiceError("no id in the response")
        return f"{PREFIXES[kind]}{allocated}"
