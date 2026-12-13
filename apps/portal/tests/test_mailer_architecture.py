"""Unit tests for Phase 5: DBERT Mailer Architecture Enforcement."""

import os
import pytest
from unittest.mock import patch

def test_mailer_endpoint_default_configuration():
    from app import CPANEL_EMAIL_API_URL, EMAIL_PROVIDER
    assert CPANEL_EMAIL_API_URL == os.environ.get("CPANEL_EMAIL_API_URL", "")
    assert EMAIL_PROVIDER in ("smtp", "cpanel_api")


@patch("requests.post")
def test_unconfigured_mailer_does_not_contact_any_default_host(mock_post, monkeypatch):
    from app import _cpanel_api_send, _build_email_message
    monkeypatch.setattr("app.CPANEL_EMAIL_API_URL", "")
    msg = _build_email_message("test@example.com", "Test Subject", "<p>Test Body</p>", "transactional")
    with pytest.raises(RuntimeError, match="CPANEL_EMAIL_API_URL not configured"):
        _cpanel_api_send(msg, "test@example.com")
    mock_post.assert_not_called()


@patch("requests.post")
def test_dbert_mailer_http_dispatch(mock_post, monkeypatch):
    monkeypatch.setattr("app.CPANEL_EMAIL_API_URL", "https://mail.example.test/send")
    mock_post.return_value.status_code = 200
    mock_post.return_value.json.return_value = {"status": "success", "message": "Queued"}

    from app import _cpanel_api_send, _build_email_message
    msg = _build_email_message("test@example.com", "Test Subject", "<p>Test Body</p>", "transactional")
    _cpanel_api_send(msg, "test@example.com")

    mock_post.assert_called_once()
    call_args = mock_post.call_args
    assert call_args[0][0] == "https://mail.example.test/send"
    assert call_args.kwargs["json"]["to"] == "test@example.com"
    assert call_args.kwargs["json"]["subject"] == "Test Subject"
    assert call_args.kwargs["verify"] is True
    assert call_args.kwargs["allow_redirects"] is False


@patch("requests.post")
def test_plaintext_mailer_is_rejected_before_dispatch(mock_post, monkeypatch):
    from app import _cpanel_api_send
    monkeypatch.setattr("app.CPANEL_EMAIL_API_URL", "http://mail.example.test/send")
    with pytest.raises(RuntimeError, match="HTTPS"):
        _cpanel_api_send(None, "recipient@campus.local")
    mock_post.assert_not_called()


@patch("smtplib.SMTP")
def test_portal_smtp_requires_verified_tls(smtp):
    import ssl
    from app import _send_smtp_single
    connection = smtp.return_value.__enter__.return_value
    connection.starttls.side_effect = ssl.SSLCertVerificationError("untrusted")
    with pytest.raises(ssl.SSLCertVerificationError):
        _send_smtp_single("mail.example.test", 587, "sender@campus.local", "synthetic-test-password",
                          "sender@campus.local", "recipient@campus.local", "Test")
    connection.login.assert_not_called()
    connection.sendmail.assert_not_called()
