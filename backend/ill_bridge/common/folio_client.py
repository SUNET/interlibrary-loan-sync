from __future__ import annotations

import os
import time
import uuid
from collections.abc import Mapping
from typing import Any

import httpx2
from ill_bridge.common.models import (
    LibraryInformation,
    ProviderRequestObservation,
    ReceivingLibrary,
)
from typing_extensions import Self


class FolioApiClient:
    """Async FOLIO API client with cached Keycloak authentication."""

    def __init__(
        self,
        username: str,
        secret: str,
        auth_base_url: str = "https://auth.sunet-test.bibliotek.sunet.se",
        api_base_url: str = "https://api.sunet-test.bibliotek.sunet.se",
        realm: str = "diku",
        tenant: str = "diku",
        timeout: float | httpx2.Timeout = 30.0,
        verify_ssl: bool = True,
    ) -> None:
        self.username = username
        self.secret = secret
        self.auth_base_url = auth_base_url.rstrip("/")
        self.api_base_url = api_base_url.rstrip("/") + "/"
        self.realm = realm
        self.tenant = tenant
        self._timeout = httpx2.Timeout(timeout)
        self._verify_ssl = verify_ssl
        self._session: httpx2.AsyncClient | None = None
        self._access_token: str | None = None
        self._token_obtained_at = 0.0
        self._token_ttl = 250.0

    def _get_session(self) -> httpx2.AsyncClient:
        if self._session is None or self._session.is_closed:
            self._session = httpx2.AsyncClient(
                base_url=self.api_base_url,
                verify=self._verify_ssl,
                timeout=self._timeout,
                headers={"Accept": "application/json"},
            )
        return self._session

    @property
    def session(self) -> httpx2.AsyncClient:
        return self._get_session()

    async def _get_access_token(self) -> str:
        """Return a cached access token, refreshing it when necessary."""
        if (
            self._access_token is not None
            and time.monotonic() - self._token_obtained_at < self._token_ttl
        ):
            return self._access_token

        try:
            response = await self.session.post(
                f"{self.auth_base_url}/realms/{self.realm}/protocol/openid-connect/token",
                data={
                    "grant_type": "client_credentials",
                    "client_id": self.username,
                    "client_secret": self.secret,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            response.raise_for_status()
            payload = response.json()
            access_token = payload["access_token"]
            if not isinstance(access_token, str):
                raise TypeError
        except httpx2.HTTPError as exc:
            raise AuthenticationError("Failed to obtain access token") from exc
        except (KeyError, TypeError, ValueError) as exc:
            raise AuthenticationError(
                "Authentication response has no access token"
            ) from exc

        self._token_obtained_at = time.monotonic()
        self._token_ttl = max(float(payload.get("expires_in", 300)) - 50, 0)
        self._access_token = access_token
        return access_token

    async def _headers(self, content_type: str = "application/json") -> dict[str, str]:
        return {
            "Authorization": f"Bearer {await self._get_access_token()}",
            "Content-Type": content_type,
            "x-okapi-tenant": self.tenant,
        }

    @staticmethod
    def _path(endpoint: str) -> str:
        return endpoint.lstrip("/")

    async def get(
        self,
        endpoint: str,
        params: Mapping[str, str | int | float | bool | None] | None = None,
        **kwargs: Any,
    ) -> httpx2.Response:
        return await self.session.get(
            self._path(endpoint),
            headers=await self._headers(),
            params=params,
            **kwargs,
        )

    async def post(
        self,
        endpoint: str,
        json_data: Any = None,
        data: Any = None,
        **kwargs: Any,
    ) -> httpx2.Response:
        content_type = (
            "application/json"
            if json_data is not None
            else "application/x-www-form-urlencoded"
        )
        return await self.session.post(
            self._path(endpoint),
            headers=await self._headers(content_type),
            json=json_data,
            data=data,
            **kwargs,
        )

    async def put(
        self,
        endpoint: str,
        json_data: Any = None,
        data: Any = None,
        **kwargs: Any,
    ) -> httpx2.Response:
        return await self._write("PUT", endpoint, json_data, data, **kwargs)

    async def patch(
        self,
        endpoint: str,
        json_data: Any = None,
        data: Any = None,
        **kwargs: Any,
    ) -> httpx2.Response:
        return await self._write("PATCH", endpoint, json_data, data, **kwargs)

    async def _write(
        self,
        method: str,
        endpoint: str,
        json_data: Any,
        data: Any,
        **kwargs: Any,
    ) -> httpx2.Response:
        content_type = (
            "application/json"
            if json_data is not None
            else "application/x-www-form-urlencoded"
        )
        return await self.session.request(
            method,
            self._path(endpoint),
            headers=await self._headers(content_type),
            json=json_data,
            data=data,
            **kwargs,
        )

    async def delete(self, endpoint: str, **kwargs: Any) -> httpx2.Response:
        return await self.session.delete(
            self._path(endpoint), headers=await self._headers(), **kwargs
        )

    def invalidate_token(self) -> None:
        self._access_token = None
        self._token_obtained_at = 0.0

    @property
    async def access_token(self) -> str:
        return await self._get_access_token()

    async def close(self) -> None:
        if self._session and not self._session.is_closed:
            await self._session.aclose()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, exc_type: object, exc: object, tb: object) -> None:
        await self.close()


def get_defaults():
    tenant = os.getenv("ILL_FOLIO_TENANT", None)
    realm = os.getenv("ILL_FOLIO_TENANT_REALM", None)
    username = os.getenv("ILL_FOLIO_TENANT_USERNAME", None)
    secret = os.getenv("ILL_FOLIO_TENANT_SECRET", None)
    return tenant, realm, username, secret


def get_folio_client(tenant_key: str | None = None) -> FolioApiClient:
    from ill_bridge.config import get_settings

    settings = get_settings(strict_env=False)
    environment = (
        "test" if settings.environment == "local" else settings.environment
    )
    (
        library_tenant,
        folio_tenant,
        folio_realm,
        username,
        secret,
    ) = settings.get_folio_credentials(tenant_key)

    client = FolioApiClient(
        username=username,
        secret=secret,
        auth_base_url=(
            f"https://auth.{library_tenant.lower()}-{environment}.bibliotek.sunet.se"
        ),
        api_base_url=(
            f"https://api.{library_tenant.lower()}-{environment}.bibliotek.sunet.se"
        ),
        realm=folio_realm,
        tenant=folio_tenant,
    )

    print(
        f"Creating FOLIO client for tenant '{library_tenant}' (FOLIO tenant: '{folio_tenant}', realm: '{folio_realm}') in environment '{environment}'"
    )
    print(f"===> Auth base URL: {client.auth_base_url}")
    print(f"===> API base URL: {client.api_base_url}")
    return client


async def api_get(
    client,
    endpoint: str,
    params: dict | None = None,
) -> list[dict]:
    """General GET request to retrieve all records from a FOLIO endpoint."""
    if params is None:
        params = {"limit": 1000, "offset": 0}
    response = await client.get(endpoint, params=params)
    response.raise_for_status()
    data = await response.json()
    return data


async def get_address_types(client: FolioApiClient) -> list[dict]:
    """Retrieve FOLIO address types."""
    response = await client.get(
        "addresstypes",
        params={
            "limit": 2000,
        },
    )
    response.raise_for_status()
    address_types = response.json().get("addressTypes", [])
    if not address_types:
        raise ValueError("FOLIO address types not found")
    return address_types

# https://api.bth-test.bibliotek.sunet.se/addresstypes?query=cql.allRecords=1 sortby addressType&limit=2000
async def get_address_type_id(client: FolioApiClient, address_type: str) -> str:
    """Retrieve the ID of a FOLIO address type by name."""
    response = await client.get(
        "addresstypes",
        params={
            "query": f'addressType=="{address_type}"',
            "limit": 2000,
        },
    )
    response.raise_for_status()
    address_types = response.json().get("addressTypes", [])
    if not address_types:
        return None
    return address_types[0]["id"]


async def get_folio_patron_group(
    client: FolioApiClient, group_name: str
) -> dict | None:
    """Retrieve a FOLIO patron group by name."""
    response = await client.get(
        "groups",
        params={
            "query": f'group=="{group_name}"',
            "limit": 1000,
        },
    )
    response.raise_for_status()
    user_groups = response.json().get("usergroups", [])
    patron_group = next(
        (group for group in user_groups if group.get("group") == group_name),
        None,
    )

    if patron_group is None:
        raise ValueError(f"FOLIO patron group '{group_name}' not found")

    return patron_group


async def generate_next_barcode(
    client: FolioApiClient,
    *,
    generator: str,
    sequence: str,
) -> str:
    """Request the next barcode from mod-service-interaction (consumes a sequence number)."""
    response = await client.get(
        "servint/numberGenerators/getNextNumber",
        params={"generator": generator, "sequence": sequence},
    )
    response.raise_for_status()
    data = response.json()
    status = data.get("status")
    next_value = data.get("nextValue")
    if status not in ("OK", "WARNING") or not next_value:
        raise RuntimeError(f"Number generator returned error: {data}")
    if status == "WARNING":
        print(f"[WARN] number generator warning: {data.get('message') or data}")
    return str(next_value)


async def create_folio_requesting_library(
    client: FolioApiClient,
    receiving_library: ReceivingLibrary | LibraryInformation,
    patron_group_id: str,
    *,
    address_type_id: str | None = None,
    barcode: str | None = None,
    generator: str | None = None,
    sequence: str | None = None,
) -> dict:
    """Create a FOLIO requesting library unless it already exists."""
    username = receiving_library.library_code
    existing_response = await client.get(
        "users",
        params={"query": f'username=="{username}"', "limit": 1},
    )
    existing_response.raise_for_status()
    existing_users = existing_response.json().get("users", [])
    if existing_users:
        response = {
            "id": existing_users[0].get("id"),
            "status_code": existing_response.status_code,
            "text": existing_response.text,
            "url": existing_response.url,
            "is_success": existing_response.is_success,
            "is_error": existing_response.is_error,
            "created": False,
        }
        print(
            f"Requesting library '{username}' already exists in FOLIO. Skipping creation."
        )
        return response

    email = (
        receiving_library.email_general
        if isinstance(receiving_library, LibraryInformation)
        else (receiving_library.email or "")
    )
    phone = (
        receiving_library.phone
        if isinstance(receiving_library, LibraryInformation)
        else ""
    )
    country_code = (
        receiving_library.country_code.upper()
        if isinstance(receiving_library, LibraryInformation)
        and receiving_library.country_code
        else ""
    )

    personal: dict[str, Any] = {
        "preferredContactTypeId": "002",
        "phone": phone,
        "email": email,
        "lastName": receiving_library.name or "",
    }
    if address_type_id is not None:
        personal["addresses"] = [
            {
                "addressLine1": receiving_library.address1 or "",
                "city": receiving_library.city or "",
                "postalCode": receiving_library.zip_code or "",
                "addressTypeId": address_type_id,
                "countryId": country_code,
            }
        ]

    if barcode is None and generator and sequence:
        barcode = await generate_next_barcode(
            client, generator=generator, sequence=sequence
        )

    payload: dict[str, Any] = {
        "active": True,
        "personal": personal,
        "username": receiving_library.library_code,
        "type": "",
        "preferredEmailCommunication": [],
        "patronGroup": patron_group_id,
        "id": str(uuid.uuid4()),
        "departments": [],
    }
    if barcode is not None:
        payload["barcode"] = barcode
    response = await client.post("users", json_data=payload)
    response.raise_for_status()
    return {
        "id": payload["id"],
        "status_code": response.status_code,
        "text": response.text,
        "url": response.url,
        "is_success": response.is_success,
        "is_error": response.is_error,
        "created": True,
    }


class AuthenticationError(Exception):
    """Raised when FOLIO authentication fails."""
