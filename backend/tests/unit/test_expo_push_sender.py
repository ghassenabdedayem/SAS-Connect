"""`ExpoPushSender` avec transport HTTP simulé — SPECS §10.3."""

from __future__ import annotations

import json
from uuid import uuid4

import httpx

from app.adapters.expo_push_sender import ExpoPushSender
from app.ports.push_sender import PushMessage


def _message(token: str) -> PushMessage:
    return PushMessage(device_id=uuid4(), push_token=token, title="t", body="b", data={"k": "v"})


async def test_send_batch_maps_tickets() -> None:
    seen: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("authorization")
        seen["payload"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "data": [
                    {"status": "ok", "id": "ticket-1"},
                    {
                        "status": "error",
                        "message": "gone",
                        "details": {"error": "DeviceNotRegistered"},
                    },
                    {
                        "status": "error",
                        "message": "boom",
                        "details": {"error": "MessageRateExceeded"},
                    },
                ]
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        sender = ExpoPushSender(
            base_url="https://exp.host/--/api/v2/push", access_token="tok", client=client
        )
        results = await sender.send_batch([_message("A"), _message("B"), _message("C")])

    assert seen["auth"] == "Bearer tok"
    assert seen["payload"][0]["to"] == "A" and seen["payload"][0]["channelId"] == "default"  # type: ignore[index]
    assert [r.status for r in results] == ["SENT", "UNREGISTERED", "FAILED"]
    assert results[0].provider_message_id == "ticket-1"
    assert results[2].error_code == "MessageRateExceeded"


async def test_network_error_becomes_failed_results() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no network")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        sender = ExpoPushSender(client=client)
        results = await sender.send_batch([_message("A")])
        receipts = await sender.check_receipts(["x"])
    assert results[0].status == "FAILED" and results[0].error_code == "NETWORK_ERROR"
    assert receipts == {}


async def test_check_receipts() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "data": {
                    "t1": {"status": "ok"},
                    "t2": {"status": "error", "details": {"error": "DeviceNotRegistered"}},
                }
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        sender = ExpoPushSender(client=client)
        receipts = await sender.check_receipts(["t1", "t2"])
    assert receipts["t1"].status == "DELIVERED" and receipts["t2"].status == "UNREGISTERED"
