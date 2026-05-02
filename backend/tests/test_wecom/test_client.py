import time
from unittest.mock import patch, Mock

import pytest

from app.wecom.client import WeComClient, TokenManager, WeComAPIError


class TestTokenManager:
    def test_get_token_caches(self):
        """TokenManager caches token and reuses within expiry."""
        corpid, secret = "cid", "cs"
        manager = TokenManager(corpid, secret)
        manager._token = "cached_token"
        manager._expires_in = 7200
        manager._acquired_at = time.time()

        token = manager.get_valid_token()
        assert token == "cached_token"

    def test_get_token_refreshes_after_expiry(self):
        """TokenManager fetches new token after expiry."""
        manager = TokenManager("cid", "cs")
        manager._token = "expired_token"
        manager._expires_in = 1
        manager._acquired_at = time.time() - 2

        with patch("app.wecom.client.httpx.get") as mock_get:
            mock_get.return_value.json.return_value = {
                "access_token": "new_token", "expires_in": 7200
            }
            token = manager.get_valid_token()
            assert token == "new_token"

    def test_get_token_refreshes_before_expiry_threshold(self):
        """TokenManager refreshes when within the 600s threshold."""
        manager = TokenManager("cid", "cs")
        manager._token = "old_token"
        manager._expires_in = 1200
        manager._acquired_at = time.time() - 601  # past the 600s threshold

        with patch("app.wecom.client.httpx.get") as mock_get:
            mock_get.return_value.json.return_value = {
                "access_token": "refreshed_token", "expires_in": 7200
            }
            token = manager.get_valid_token()
            assert token == "refreshed_token"
            mock_get.assert_called_once()


class TestWeComClient:
    def test_send_textcard_message_success(self):
        """Sending a textcard message succeeds."""
        client = WeComClient("corpid", 1000002, "secret")
        client.token_manager.get_valid_token = Mock(return_value="fake_token")

        with patch("app.wecom.client.httpx.Client") as mock_client_cls:
            mock_client = Mock()
            mock_client_cls.return_value.__enter__.return_value = mock_client
            mock_response = Mock()
            mock_response.json.return_value = {"errcode": 0, "errmsg": "ok"}
            mock_client.send.return_value = mock_response

            result = client.send_textcard_message(
                touser="@all",
                title="Test",
                description="Test desc",
                url="http://example.com",
            )
            assert result["errcode"] == 0

    def test_send_textcard_message_failure_raises(self):
        """Sending a message with API error raises WeComAPIError."""
        client = WeComClient("corpid", 1000002, "secret")
        client.token_manager.get_valid_token = Mock(return_value="fake_token")

        with patch("app.wecom.client.httpx.Client") as mock_client_cls:
            mock_client = Mock()
            mock_client_cls.return_value.__enter__.return_value = mock_client
            mock_response = Mock()
            mock_response.json.return_value = {"errcode": 42001, "errmsg": "token expired"}
            mock_client.send.return_value = mock_response

            with pytest.raises(WeComAPIError) as excinfo:
                client.send_textcard_message(
                    touser="@all", title="T", description="D", url="http://e.com",
                )
            assert excinfo.value.errcode == 42001

    def test_send_textcard_message_retries_on_token_expired(self):
        """Automatically retries when token is expired (42001)."""
        client = WeComClient("corpid", 1000002, "secret")
        client.token_manager.get_valid_token = Mock(
            side_effect=["expired_token", "new_token"]
        )

        with patch("app.wecom.client.httpx.Client") as mock_client_cls:
            mock_client = Mock()
            mock_client_cls.return_value.__enter__.return_value = mock_client

            resp1 = Mock()
            resp1.json.return_value = {"errcode": 42001, "errmsg": "token expired"}
            resp2 = Mock()
            resp2.json.return_value = {"errcode": 0, "errmsg": "ok"}
            mock_client.send.side_effect = [resp1, resp2]

            result = client.send_textcard_message(
                touser="@all", title="T", description="D", url="http://e.com",
            )
            assert result["errcode"] == 0
            assert client.token_manager.get_valid_token.call_count == 2
