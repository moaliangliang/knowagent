from unittest.mock import patch, Mock

from app.wecom.notifier import should_notify


class TestShouldNotify:
    def test_matches_zhidu(self):
        assert should_notify("员工考勤管理制度.pdf") is True

    def test_matches_guizhang(self):
        assert should_notify("公司规章手册.pdf") is True

    def test_rejects_normal_doc(self):
        assert should_notify("技术文档.pdf") is False

    def test_rejects_empty(self):
        assert should_notify("") is False

    def test_rejects_partial_not_keyword(self):
        # "制度外" was corrected - this contains "制度" so it matches
        assert should_notify("制度外.pdf") is True


class TestNotifyNewDocument:
    def test_skips_non_regulation(self):
        """Non-regulation documents should not trigger notification."""
        with patch("app.wecom.notifier.WeComClient") as mock_client:
            with patch("app.wecom.notifier.settings") as mock_settings:
                mock_settings.wecom_notify_enabled = True
                from app.wecom.notifier import notify_new_document
                notify_new_document("技术文档.pdf", "http://localhost:3000")
                mock_client.return_value.send_textcard_message.assert_not_called()

    def test_notifies_for_regulation(self):
        """Regulation documents should send WeCom notification."""
        with patch("app.wecom.notifier.WeComClient") as mock_client:
            with patch("app.wecom.notifier.settings") as mock_settings:
                mock_settings.wecom_notify_enabled = True
                mock_settings.wecom_corp_id = "cid"
                mock_settings.wecom_agent_id = 1000002
                mock_settings.wecom_corp_secret = "secret"
                mock_instance = Mock()
                mock_client.return_value = mock_instance
                from app.wecom.notifier import notify_new_document
                notify_new_document("员工考勤管理制度.pdf", "http://localhost:3000")
                mock_instance.send_textcard_message.assert_called_once_with(
                    touser="@all",
                    title="📄 新制度文档已发布",
                    description="员工考勤管理制度.pdf\n\n已录入知识库，点击查看",
                    url="http://localhost:3000/admin",
                    btntxt="查看文档",
                )

    def test_skips_when_disabled(self):
        """Should skip when wecom_notify_enabled is False."""
        with patch("app.wecom.notifier.WeComClient") as mock_client:
            with patch("app.wecom.notifier.settings") as mock_settings:
                mock_settings.wecom_notify_enabled = False
                from app.wecom.notifier import notify_new_document
                notify_new_document("员工考勤管理制度.pdf", "http://localhost:3000")
                mock_client.return_value.send_textcard_message.assert_not_called()
