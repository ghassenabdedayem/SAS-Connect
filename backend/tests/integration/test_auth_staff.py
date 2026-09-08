"""Authentification staff et gestion des comptes — SPECS §7.3, §7.6, §8.3, §8.4.

Critères d'acceptation phase B : 4 (super admin → agent validé → connexion), 5 (agent non validé
refusé), 7 (rate limiting), et contrôle d'autorisation serveur (§3.2).
"""

from __future__ import annotations

import uuid

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routers.auth_staff import COOKIE_NAME, CSRF_HEADER, CSRF_VALUE
from app.core.config import Settings
from app.core.security import TokenCodec, get_password_hasher
from app.domain.enums import Role, UserStatus
from tests.integration.conftest import client_from
from tests.integration.factories import make_user

PASSWORD = "MotDePasse-Solide-2026"


async def create_user(
    session: AsyncSession,
    settings: Settings,
    *,
    role: Role = Role.AGENT,
    status: UserStatus = UserStatus.ACTIF,
    password: str = PASSWORD,
) -> str:
    user = await make_user(
        session,
        role=role,
        status=status,
        password_hash=get_password_hasher(settings).hash(password),
    )
    await session.commit()
    return user.username


async def login(
    client: httpx.AsyncClient, username: str, password: str = PASSWORD
) -> httpx.Response:
    return await client.post(
        "/api/v1/auth/staff/login", json={"username": username, "password": password}
    )


def bearer(response: httpx.Response) -> dict[str, str]:
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


# --- Inscription -----------------------------------------------------------------------------


async def test_register_creates_pending_account(client: httpx.AsyncClient) -> None:
    response = await client.post(
        "/api/v1/auth/staff/register",
        json={"username": "Agent.One", "password": PASSWORD, "full_name": " Amel Trabelsi "},
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["username"] == "agent.one"
    assert body["status"] == "EN_ATTENTE_VALIDATION"

    duplicate = await client.post(
        "/api/v1/auth/staff/register",
        json={"username": "agent.one", "password": PASSWORD, "full_name": "X Y"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["code"] == "USERNAME_TAKEN"


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"username": "A!", "password": PASSWORD, "full_name": "X Y"}, "username"),
        ({"username": "agent2", "password": "court", "full_name": "X Y"}, "password"),
        ({"username": "agent3", "password": PASSWORD, "full_name": "X"}, "full_name"),
    ],
)
async def test_register_validation(
    client: httpx.AsyncClient, payload: dict[str, str], field: str
) -> None:
    response = await client.post("/api/v1/auth/staff/register", json=payload)
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "VALIDATION_ERROR"
    assert any(err["field"] == field for err in body["details"]["errors"])


async def test_register_rate_limited_per_ip(app: FastAPI, app_settings: Settings) -> None:
    async with client_from(app, "10.9.9.9") as client:
        for i in range(app_settings.staff_register_limit_per_ip_24h):
            response = await client.post(
                "/api/v1/auth/staff/register",
                json={"username": f"reg{i}", "password": PASSWORD, "full_name": "X Y"},
            )
            assert response.status_code == 201
        blocked = await client.post(
            "/api/v1/auth/staff/register",
            json={"username": "regx", "password": PASSWORD, "full_name": "X Y"},
        )
    assert blocked.status_code == 429
    assert blocked.json()["code"] == "RATE_LIMITED"
    assert int(blocked.headers["retry-after"]) > 0


# --- Connexion -------------------------------------------------------------------------------


async def test_pending_account_cannot_login_even_with_right_password(
    client: httpx.AsyncClient, session: AsyncSession, app_settings: Settings
) -> None:
    username = await create_user(session, app_settings, status=UserStatus.EN_ATTENTE_VALIDATION)
    response = await login(client, username)
    assert response.status_code == 403
    assert response.json()["code"] == "ACCOUNT_NOT_ACTIVE"
    assert response.json()["details"] == {"status": "EN_ATTENTE_VALIDATION"}
    assert COOKIE_NAME not in response.cookies


async def test_wrong_password_and_unknown_user_are_indistinguishable(
    client: httpx.AsyncClient, session: AsyncSession, app_settings: Settings
) -> None:
    username = await create_user(session, app_settings, status=UserStatus.EN_ATTENTE_VALIDATION)
    wrong = await login(client, username, "MauvaisMotDePasse123")
    unknown = await login(client, "nobody-here", "MauvaisMotDePasse123")
    assert wrong.status_code == unknown.status_code == 401
    wrong_body, unknown_body = wrong.json(), unknown.json()
    wrong_body.pop("request_id")
    unknown_body.pop("request_id")
    assert wrong_body == unknown_body
    assert wrong_body["code"] == "INVALID_CREDENTIALS"


async def test_login_sets_httponly_refresh_cookie(
    client: httpx.AsyncClient, session: AsyncSession, app_settings: Settings
) -> None:
    username = await create_user(session, app_settings)
    response = await login(client, username)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == app_settings.access_token_ttl_staff_seconds
    assert body["user"]["username"] == username
    assert body["user"]["role"] == "AGENT"
    set_cookie = response.headers["set-cookie"]
    assert f"{COOKIE_NAME}=" in set_cookie
    assert "HttpOnly" in set_cookie
    assert "Path=/api/v1/auth/staff" in set_cookie
    assert "SameSite=strict" in set_cookie.lower().replace("samesite", "SameSite")

    me = await client.get("/api/v1/auth/staff/me", headers=bearer(response))
    assert me.status_code == 200
    assert me.json()["username"] == username


async def test_login_rate_limited_after_failures(
    client: httpx.AsyncClient, session: AsyncSession, app_settings: Settings
) -> None:
    username = await create_user(session, app_settings)
    for _ in range(app_settings.staff_login_limit_per_user_15m):
        assert (await login(client, username, "MauvaisMotDePasse123")).status_code == 401
    blocked = await login(client, username)  # même le bon mot de passe est bloqué
    assert blocked.status_code == 429
    assert blocked.json()["code"] == "RATE_LIMITED"
    assert int(blocked.headers["retry-after"]) >= 1


# --- Parcours complet : super admin valide un agent -----------------------------------------


async def test_super_admin_validates_agent_who_then_logs_in(
    client: httpx.AsyncClient, session: AsyncSession, app_settings: Settings
) -> None:
    admin = await create_user(session, app_settings, role=Role.SUPER_ADMIN)
    admin_headers = bearer(await login(client, admin))

    registered = await client.post(
        "/api/v1/auth/staff/register",
        json={"username": "nouvel.agent", "password": PASSWORD, "full_name": "Nouvel Agent"},
    )
    agent_id = registered.json()["id"]

    refused = await login(client, "nouvel.agent")
    assert refused.status_code == 403

    listing = await client.get(
        "/api/v1/admin/users", params={"status": "EN_ATTENTE_VALIDATION"}, headers=admin_headers
    )
    assert listing.status_code == 200
    assert [u["id"] for u in listing.json()["items"]] == [agent_id]
    assert listing.json()["total"] == 1

    validated = await client.post(f"/api/v1/admin/users/{agent_id}/validate", headers=admin_headers)
    assert validated.status_code == 200, validated.text
    assert validated.json()["status"] == "ACTIF"
    assert validated.json()["validated_by"]["full_name"] == "Utilisateur Test"

    again = await client.post(f"/api/v1/admin/users/{agent_id}/validate", headers=admin_headers)
    assert again.status_code == 409 and again.json()["code"] == "INVALID_USER_STATUS"

    logged = await login(client, "nouvel.agent")
    assert logged.status_code == 200
    agent_headers = bearer(logged)

    # Un agent n'atteint pas les routes admin : 403 serveur.
    forbidden = await client.get("/api/v1/admin/users", headers=agent_headers)
    assert forbidden.status_code == 403 and forbidden.json()["code"] == "FORBIDDEN"

    # Désactivation : effet immédiat sur la requête suivante de l'agent, refresh révoqué.
    deactivated = await client.post(
        f"/api/v1/admin/users/{agent_id}/deactivate", headers=admin_headers
    )
    assert deactivated.status_code == 200 and deactivated.json()["status"] == "DESACTIVE"
    me = await client.get("/api/v1/auth/staff/me", headers=agent_headers)
    assert me.status_code == 401 and me.json()["code"] == "ACCOUNT_NOT_ACTIVE"
    relogin = await login(client, "nouvel.agent")
    assert relogin.status_code == 403 and relogin.json()["details"]["status"] == "DESACTIVE"

    reactivated = await client.post(
        f"/api/v1/admin/users/{agent_id}/reactivate", headers=admin_headers
    )
    assert reactivated.status_code == 200 and reactivated.json()["status"] == "ACTIF"
    assert (await login(client, "nouvel.agent")).status_code == 200


async def test_super_admin_cannot_change_self_or_other_super_admins(
    client: httpx.AsyncClient, session: AsyncSession, app_settings: Settings
) -> None:
    admin = await create_user(session, app_settings, role=Role.SUPER_ADMIN)
    other_admin = await create_user(session, app_settings, role=Role.SUPER_ADMIN)
    headers = bearer(await login(client, admin))
    me = (await client.get("/api/v1/auth/staff/me", headers=headers)).json()
    self_deactivate = await client.post(
        f"/api/v1/admin/users/{me['id']}/deactivate", headers=headers
    )
    assert self_deactivate.status_code == 409
    assert self_deactivate.json()["code"] == "CANNOT_DEACTIVATE_SELF"

    listing = (await client.get("/api/v1/admin/users", headers=headers)).json()
    other_id = next(u["id"] for u in listing["items"] if u["username"] == other_admin)
    other = await client.post(f"/api/v1/admin/users/{other_id}/deactivate", headers=headers)
    assert other.status_code == 403

    missing = await client.post(f"/api/v1/admin/users/{uuid.uuid4()}/validate", headers=headers)
    assert missing.status_code == 404


# --- Refresh, rotation, déconnexion ---------------------------------------------------------


async def test_refresh_rotates_and_detects_reuse(
    client: httpx.AsyncClient, session: AsyncSession, app_settings: Settings
) -> None:
    username = await create_user(session, app_settings)
    first = await login(client, username)
    first_cookie = first.cookies[COOKIE_NAME]

    no_header = await client.post("/api/v1/auth/staff/refresh")
    assert no_header.status_code == 403

    refreshed = await client.post("/api/v1/auth/staff/refresh", headers={CSRF_HEADER: CSRF_VALUE})
    assert refreshed.status_code == 200, refreshed.text
    second_cookie = refreshed.cookies[COOKIE_NAME]
    assert second_cookie != first_cookie
    assert refreshed.json()["access_token"] != first.json()["access_token"]

    # Rejouer le premier jeton = réutilisation : toute la famille est révoquée.
    client.cookies.clear()
    client.cookies.set(COOKIE_NAME, first_cookie)
    reuse = await client.post("/api/v1/auth/staff/refresh", headers={CSRF_HEADER: CSRF_VALUE})
    assert reuse.status_code == 401 and reuse.json()["code"] == "INVALID_REFRESH_TOKEN"
    client.cookies.clear()
    client.cookies.set(COOKIE_NAME, second_cookie)
    after_reuse = await client.post("/api/v1/auth/staff/refresh", headers={CSRF_HEADER: CSRF_VALUE})
    assert after_reuse.status_code == 401


async def test_logout_revokes_refresh_token(
    client: httpx.AsyncClient, session: AsyncSession, app_settings: Settings
) -> None:
    username = await create_user(session, app_settings)
    logged = await login(client, username)
    assert logged.status_code == 200
    out = await client.post("/api/v1/auth/staff/logout")
    assert out.status_code == 204
    assert "max-age=0" in out.headers["set-cookie"].lower()
    # Le cookie effacé côté client : on rejoue l'ancien jeton explicitement.
    client.cookies.set(
        COOKIE_NAME, logged.cookies[COOKIE_NAME], domain="test", path="/api/v1/auth/staff"
    )
    refreshed = await client.post("/api/v1/auth/staff/refresh", headers={CSRF_HEADER: CSRF_VALUE})
    assert refreshed.status_code == 401


# --- Jetons : type et absence -----------------------------------------------------------------


async def test_customer_token_is_refused_on_staff_routes(
    client: httpx.AsyncClient, app: FastAPI
) -> None:
    container = app.state.container
    codec = TokenCodec(container.jwt_key, container.settings.jwt_issuer)
    token, _ = codec.issue(
        subject=uuid.uuid4(),
        typ="customer",
        role=Role.CLIENT,
        ttl_seconds=60,
        device_id=uuid.uuid4(),
    )
    response = await client.get(
        "/api/v1/auth/staff/me", headers={"Authorization": f"Bearer {token}"}
    )
    assert response.status_code == 401 and response.json()["code"] == "UNAUTHENTICATED"

    missing = await client.get("/api/v1/auth/staff/me")
    assert missing.status_code == 401

    garbage = await client.get("/api/v1/auth/staff/me", headers={"Authorization": "Bearer nope"})
    assert garbage.status_code == 401
