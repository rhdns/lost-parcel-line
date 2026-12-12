import asyncio
import os
from threading import Event
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, patch
from xml.etree.ElementTree import fromstring

import httpx
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from twilio.request_validator import RequestValidator

from app import app, classify
from game import CLUES, WITNESSES, Mystery, fallback


class MysteryTests(TestCase):
    def test_requires_distinct_clues_and_correct_suspect(self):
        game = Mystery()
        game.reply("parcel")
        game.reply("parcel")
        self.assertIn("at least two", game.reply("guess", "mara"))
        game.reply("ledger")
        self.assertIn("doesn't fit", game.reply("guess", "ivo"))
        self.assertFalse(game.solved)
        self.assertIn("signed out", game.reply("guess", "mara"))
        self.assertTrue(game.solved)

    def test_recap_and_state_isolation(self):
        first, second = Mystery(), Mystery()
        first.reply("ledger")
        self.assertEqual(first.reply("recap"), CLUES["ledger"])
        self.assertNotIn(CLUES["ledger"], second.reply("recap"))

    def test_testimony_appears_in_recap_once_and_counts_as_evidence(self):
        game = Mystery()
        self.assertEqual(game.reply("witness", "ivo"), WITNESSES["ivo"])
        game.reply("witness", "ivo")
        self.assertEqual(game.reply("recap"), WITNESSES["ivo"])
        self.assertIn("at least two", game.reply("guess", "mara"))
        game.reply("ledger")
        self.assertIn("signed out", game.reply("guess", "mara"))

    def test_outage_commands(self):
        self.assertEqual(fallback("Please check the ledger"), ("ledger", ""))
        self.assertEqual(fallback("I choose Mara"), ("guess", "mara"))
        self.assertEqual(fallback("I don't choose Mara"), ("other", ""))
        self.assertEqual(fallback("Is that Mara?"), ("other", ""))


class RelayTests(TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {
            "PUBLIC_ORIGIN": "https://parcel.example",
            "TWILIO_AUTH_TOKEN": "test-token",
            "OPENAI_API_KEY": "",
        }))
        self.client = self.enterContext(TestClient(app))
        self.validator = RequestValidator("test-token")

    def signed(self, url, params=None):
        return {"x-twilio-signature": self.validator.compute_signature(url, params or {})}

    def test_webhook_requires_signature_and_returns_twiml(self):
        self.assertEqual(self.client.post("/voice").status_code, 403)
        params = {"CallSid": "CA-test"}
        response = self.client.post("/voice", data=params, headers=self.signed(
            "https://parcel.example/voice", params
        ))
        self.assertEqual(response.status_code, 200)
        relay = fromstring(response.content).find("Connect/ConversationRelay")
        self.assertEqual(relay.attrib["url"], "wss://parcel.example/relay")
        self.assertEqual(relay.attrib["interruptible"], "speech")
        self.assertEqual(relay.attrib["reportInputDuringAgentSpeech"], "speech")

    def test_websocket_requires_signature(self):
        with self.assertRaises(WebSocketDisconnect):
            with self.client.websocket_connect("/relay"):
                self.fail("Unsigned handshake was accepted")

    def test_signed_websocket_ignores_partial_prompt_and_plays_clue(self):
        with self.client.websocket_connect("/relay", headers=self.signed(
            "wss://parcel.example/relay"
        )) as ws:
            ws.send_json({"type": "setup"})
            ws.send_json({"type": "prompt", "last": False, "voicePrompt": "roster"})
            ws.send_json({"type": "prompt", "last": True, "voicePrompt": "ledger"})
            self.assertEqual(ws.receive_json(), {
                "type": "text", "token": CLUES["ledger"], "last": True,
            })
            ws.send_json({"type": "prompt", "last": True, "voicePrompt": "interview Ivo"})
            self.assertEqual(ws.receive_json()["token"], WITNESSES["ivo"])
            ws.send_json({"type": "interrupt"})
            ws.send_json({"type": "prompt", "last": True, "voicePrompt": "Say that again."})
            self.assertEqual(ws.receive_json()["token"], WITNESSES["ivo"])
            ws.send_json({"type": "prompt", "last": True, "voicePrompt": "recap"})
            self.assertEqual(ws.receive_json()["token"], f'{CLUES["ledger"]} {WITNESSES["ivo"]}')
            ws.send_json({"type": "prompt", "last": True, "voicePrompt": "choose Mara"})
            self.assertIn("signed out", ws.receive_json()["token"])

    def test_interrupt_cancels_pending_response(self):
        started, cancelled = Event(), Event()

        async def model(client, transcript):
            if transcript == "roster":
                started.set()
                try:
                    await asyncio.sleep(30)
                finally:
                    cancelled.set()
            return transcript, ""

        with patch("app.classify", side_effect=model):
            with self.client.websocket_connect("/relay", headers=self.signed(
                "wss://parcel.example/relay"
            )) as ws:
                ws.send_json({"type": "setup"})
                ws.send_json({"type": "prompt", "last": True, "voicePrompt": "roster"})
                self.assertTrue(started.wait(2))
                ws.send_json({"type": "interrupt"})
                ws.send_json({"type": "prompt", "last": True, "voicePrompt": "ledger"})
                self.assertTrue(cancelled.wait(2))
                self.assertEqual(ws.receive_json()["token"], CLUES["ledger"])


class ModelTests(IsolatedAsyncioTestCase):
    async def test_exact_commands_skip_model(self):
        client = AsyncMock()
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test"}):
            self.assertEqual(await classify(client, "Ledger."), ("ledger", ""))
            self.assertEqual(await classify(client, "Interview Ivo!"), ("witness", "ivo"))
            self.assertEqual(await classify(client, "Say that again."), ("repeat", ""))
        client.post.assert_not_awaited()

    async def test_model_witness_action_and_service_error_fallback(self):
        responses = iter([
            httpx.Response(200, json={"choices": [{"message": {
                "content": '{"action":"witness","suspect":"nell"}',
            }}]}),
            httpx.Response(503),
        ])
        transport = httpx.MockTransport(lambda request: next(responses))
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test"}):
            async with httpx.AsyncClient(transport=transport) as client:
                self.assertEqual(await classify(client, "Put the map restorer through"), ("witness", "nell"))
                self.assertEqual(await classify(client, "Please read the ledger"), ("ledger", ""))
