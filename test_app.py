import os
from unittest import TestCase
from unittest.mock import patch
from xml.etree.ElementTree import fromstring

from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect
from twilio.request_validator import RequestValidator

from app import app
from game import CLUES, Mystery, fallback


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
                "interruptible": "speech",
            })
            ws.send_json({"type": "interrupt"})
            ws.send_json({"type": "prompt", "last": True, "voicePrompt": "recap"})
            self.assertEqual(ws.receive_json()["token"], CLUES["ledger"])
