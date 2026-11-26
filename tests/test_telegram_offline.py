"""Integration Telegram testee localement sans token ni requete externe."""
import os
import unittest
from unittest.mock import patch

from integrations import telegram_bot as bot


class TelegramOfflineTests(unittest.TestCase):
    def test_allowlist_and_source_response(self):
        outgoing = []
        polls = []

        def fake_api(token, method, data):
            self.assertEqual(token, "FAKE_TEST_TOKEN")
            if method == "getUpdates":
                polls.append(1)
                if len(polls) > 1:
                    raise KeyboardInterrupt()
                return [
                    {"update_id": 10, "message": {
                        "chat": {"id": 999}, "text": "Question non autorisee"}},
                    {"update_id": 11, "message": {
                        "chat": {"id": 123}, "text": "Que signifie AL-03 ?"}},
                ]
            if method == "sendMessage":
                outgoing.append(data)
                return {"message_id": 1}
            raise AssertionError("Methode Telegram inattendue")

        fake_state = {"result": {
            "answer": "AL-03 demande une escalade.",
            "citations": ["P005-TABLE-1"],
            "needs_human_validation": True,
        }}

        with (
            patch.dict(os.environ, {
                "TELEGRAM_BOT_TOKEN": "FAKE_TEST_TOKEN",
                "TELEGRAM_ALLOWED_CHAT_IDS": "123",
            }),
            patch.object(bot, "telegram_api", side_effect=fake_api),
            patch.object(bot, "build_workflow", return_value=object()),
            patch.object(bot, "run_workflow", return_value=fake_state) as workflow,
        ):
            bot.main()

        self.assertEqual(len(outgoing), 1)
        self.assertEqual(outgoing[0]["chat_id"], 123)
        self.assertIn("P005-TABLE-1", outgoing[0]["text"])
        self.assertIn("Validation humaine", outgoing[0]["text"])
        workflow.assert_called_once()


if __name__ == "__main__":
    unittest.main()
