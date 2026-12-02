import os
import re
import unittest
from unittest.mock import Mock, patch

from werkzeug.security import generate_password_hash

os.environ["SECRET_KEY"] = "test-only-secret-key"
os.environ["ADMIN_EMAIL"] = "admin@example.test"
os.environ["ADMIN_PASSWORD_HASH"] = generate_password_hash("test-admin-password")

from app import app, get_db_connection
from chatbot import GabayDisasterChatbot


class DeploymentSmokeTests(unittest.TestCase):
    def setUp(self):
        app.config["TESTING"] = True
        self.client = app.test_client()
        response = self.client.get("/frontpage")
        self.assertEqual(response.status_code, 200)
        match = re.search(rb'name="csrf_token" value="([^"]+)"', response.data)
        self.assertIsNotNone(match)
        self.csrf_token = match.group(1).decode()

    def test_admin_pages_require_authentication(self):
        response = self.client.get("/admin")
        self.assertEqual(response.status_code, 302)

    def test_public_pages_render(self):
        for path in ("/", "/landing", "/frontpage", "/chatbot", "/dashboard"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)

    def test_admin_api_write_requires_authentication_and_csrf(self):
        missing_token = self.client.post("/api/hospitals", json={"name": "test"})
        self.assertEqual(missing_token.status_code, 400)

        unauthenticated = self.client.post(
            "/api/hospitals",
            json={"name": "test"},
            headers={"X-CSRFToken": self.csrf_token},
        )
        self.assertEqual(unauthenticated.status_code, 401)

    def test_location_api_rejects_out_of_area_coordinates_and_unknown_fields(self):
        with self.client.session_transaction() as session:
            session["is_admin"] = True

        headers = {"X-CSRFToken": self.csrf_token}
        base_record = {
            "name": "Test facility",
            "address": "Pasig City",
            "latitude": 14.58,
            "longitude": 121.08,
        }
        out_of_area = self.client.post(
            "/api/hospitals",
            json={**base_record, "latitude": 10.0},
            headers=headers,
        )
        self.assertEqual(out_of_area.status_code, 400)

        unknown_field = self.client.post(
            "/api/hospitals",
            json={**base_record, "table": "users"},
            headers=headers,
        )
        self.assertEqual(unknown_field.status_code, 400)

    def test_configured_admin_can_sign_in(self):
        response = self.client.post(
            "/signin",
            data={
                "email": os.environ["ADMIN_EMAIL"],
                "password": "test-admin-password",
                "csrf_token": self.csrf_token,
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json["is_admin"])

    def test_database_url_uses_postgresql_scheme_and_request_scoped_connection(self):
        connection = Mock()
        connection.closed = 0
        with patch.dict(os.environ, {"DATABASE_URL": "postgres://user:pass@localhost/gabay"}):
            with patch("app.psycopg2.connect", return_value=connection) as connect:
                with app.app_context():
                    self.assertIs(get_db_connection(), connection)
                    connect.assert_called_once()
                    self.assertEqual(
                        connect.call_args.args[0],
                        "postgresql://user:pass@localhost/gabay",
                    )
                connection.close.assert_called_once()

    def test_chat_rejects_empty_and_oversized_messages(self):
        empty = self.client.post(
            "/chat",
            json={"message": " "},
            headers={"X-CSRFToken": self.csrf_token},
        )
        self.assertEqual(empty.status_code, 400)

        oversized = self.client.post(
            "/chat",
            json={"message": "x" * 2001},
            headers={"X-CSRFToken": self.csrf_token},
        )
        self.assertEqual(oversized.status_code, 413)

    def test_chatbot_does_not_claim_unverified_contacts_or_live_warnings(self):
        chatbot = GabayDisasterChatbot()

        for question in (
            "What is the fire department phone number?",
            "Where are the evacuation centers?",
            "Where is the nearest hospital?",
        ):
            with self.subTest(question=question):
                answer = chatbot.get_answer(question)
                self.assertIn("no verified emergency contact or facility directory", answer)

        typhoon_answer = chatbot.get_answer("What is the current typhoon signal?")
        self.assertIn("Check PAGASA", typhoon_answer)

    def test_weather_proxy_keeps_provider_key_server_side(self):
        response_data = {
            "location": {"name": "Pasig"},
            "current": {"temp_c": 30},
            "alerts": {"alert": []},
        }
        provider_response = Mock()
        provider_response.json.return_value = response_data
        provider_response.raise_for_status.return_value = None
        with patch.dict(os.environ, {"WEATHER_API_KEY": "test-provider-key"}):
            with patch("app.requests.get", return_value=provider_response) as get:
                response = self.client.get("/api/weather")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["location"]["name"], "Pasig")
        self.assertNotIn("test-provider-key", response.get_data(as_text=True))
        get.assert_called_once()


if __name__ == "__main__":
    unittest.main()
