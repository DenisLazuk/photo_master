"""Thin wrapper around the Immich REST API.

Only the endpoints needed by the pipeline are implemented:
- connectivity / auth check
- paginated asset metadata search
- thumbnail download
- tag create + assign
- album create + add assets

Reference: https://immich.app/docs/api
"""

from __future__ import annotations

from typing import Any, Iterator

import httpx


class ImmichError(RuntimeError):
    """Raised when the Immich API returns an error or is unreachable."""


class ImmichClient:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        timeout: float = 60.0,
    ) -> None:
        if not api_key:
            raise ImmichError(
                "IMMICH_API_KEY is empty. Set it in .env (Account Settings -> API Keys)."
            )
        self._base = base_url.rstrip("/")
        self._client = httpx.Client(
            base_url=self._base,
            headers={
                "x-api-key": api_key,
                "Accept": "application/json",
            },
            timeout=timeout,
        )

    # -- lifecycle ---------------------------------------------------------

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "ImmichClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # -- low level ---------------------------------------------------------

    def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        try:
            resp = self._client.request(method, path, **kwargs)
        except httpx.HTTPError as exc:  # network-level failure
            raise ImmichError(f"Request to {path} failed: {exc}") from exc
        if resp.status_code >= 400:
            raise ImmichError(
                f"{method} {path} -> {resp.status_code}: {resp.text[:300]}"
            )
        return resp

    def _json(self, method: str, path: str, **kwargs: Any) -> Any:
        return self._request(method, path, **kwargs).json()

    # -- connectivity ------------------------------------------------------

    def ping(self) -> dict[str, Any]:
        """Validate the server is reachable and the API key works.

        Returns the authenticated user's basic info.
        """
        # /server/ping confirms the server; /users/me confirms the API key.
        self._request("GET", "/server/ping")
        return self._json("GET", "/users/me")

    # -- assets ------------------------------------------------------------

    def iter_assets(self, page_size: int = 1000) -> Iterator[dict[str, Any]]:
        """Yield every asset's metadata using the paginated search endpoint."""
        page = 1
        while True:
            body = {
                "page": page,
                "size": page_size,
                "withExif": True,
            }
            data = self._json("POST", "/search/metadata", json=body)
            items = data.get("assets", {}).get("items", [])
            if not items:
                break
            yield from items
            next_page = data.get("assets", {}).get("nextPage")
            if not next_page:
                break
            page = int(next_page)

    def get_thumbnail(self, asset_id: str, size: str = "thumbnail") -> bytes:
        """Download an asset thumbnail. ``size`` is 'thumbnail' or 'preview'."""
        resp = self._request(
            "GET",
            f"/assets/{asset_id}/thumbnail",
            params={"size": size},
            headers={"Accept": "application/octet-stream"},
        )
        return resp.content

    # -- tags --------------------------------------------------------------

    def upsert_tags(self, names: list[str]) -> dict[str, str]:
        """Create the given (hierarchical) tags if missing.

        Returns a mapping of tag value -> tag id. Immich treats '/' as a
        hierarchy separator via the upsert endpoint.
        """
        if not names:
            return {}
        data = self._json("PUT", "/tags", json={"tags": names})
        # The endpoint returns the full tag list; map value -> id.
        result: dict[str, str] = {}
        for tag in data:
            result[tag["value"]] = tag["id"]
        return result

    def list_tags(self) -> list[dict[str, Any]]:
        return self._json("GET", "/tags")

    def delete_tag(self, tag_id: str) -> None:
        """Delete a tag, removing it from every asset it was assigned to."""
        self._request("DELETE", f"/tags/{tag_id}")

    def tag_assets(self, tag_id: str, asset_ids: list[str]) -> None:
        """Assign a tag to the given assets (idempotent on the Immich side)."""
        if not asset_ids:
            return
        self._json("PUT", f"/tags/{tag_id}/assets", json={"ids": asset_ids})

    # -- albums ------------------------------------------------------------

    def list_albums(self) -> list[dict[str, Any]]:
        return self._json("GET", "/albums")

    def create_album(self, name: str, asset_ids: list[str] | None = None) -> str:
        body: dict[str, Any] = {"albumName": name}
        if asset_ids:
            body["assetIds"] = asset_ids
        data = self._json("POST", "/albums", json=body)
        return data["id"]

    def add_to_album(self, album_id: str, asset_ids: list[str]) -> None:
        if not asset_ids:
            return
        self._json("PUT", f"/albums/{album_id}/assets", json={"ids": asset_ids})
