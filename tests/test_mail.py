"""Tests für den Resend-Adapter (adapters/mail.py, §17).

Versand-Logik und Fehlerbehandlung sind ohne echten Resend-Aufruf prüfbar: der
HTTP-POST ist injizierbar, wie bei den anderen Adaptern (brouter/github_releases).
"""

import json

import pytest

from saddlequest.adapters.mail import MailError, send_mail


def _capture_post(response: bytes = b'{"id": "msg_123"}'):
    calls = []

    def http_post(url, headers, body, timeout_s):
        calls.append({"url": url, "headers": headers, "body": json.loads(body), "timeout_s": timeout_s})
        return response

    return http_post, calls


def test_send_mail_ohne_key_ist_fehler():
    http_post, calls = _capture_post()
    with pytest.raises(MailError):
        send_mail(
            api_key="",
            to="nutzer@example.com",
            subject="Hallo",
            html="<p>Hi</p>",
            text="Hi",
            http_post=http_post,
        )
    assert calls == []  # kein Netzzugriff ohne Key


def test_send_mail_baut_request_korrekt():
    http_post, calls = _capture_post()
    message_id = send_mail(
        api_key="tok_123",
        to="nutzer@example.com",
        subject="Bestätige deine E-Mail",
        html="<p>Hi</p>",
        text="Hi",
        from_addr="SaddleQuest <noreply@saddlequest.de>",
        reply_to="support@saddlequest.de",
        http_post=http_post,
    )
    assert message_id == "msg_123"
    assert len(calls) == 1
    call = calls[0]
    assert call["url"] == "https://api.resend.com/emails"
    assert call["headers"]["Authorization"] == "Bearer tok_123"
    assert call["body"]["from"] == "SaddleQuest <noreply@saddlequest.de>"
    assert call["body"]["to"] == ["nutzer@example.com"]
    assert call["body"]["reply_to"] == "support@saddlequest.de"
    assert call["body"]["subject"] == "Bestätige deine E-Mail"


def test_send_mail_ohne_reply_to_default_kein_reply_to_im_payload():
    """Nutzerentscheidung 08.10.2026: reine Automatik-Mails vom noreply-
    Absender sollen keine Antworten einsammeln — kein Reply-To, solange keins
    explizit übergeben wird (und solange SADDLEQUEST_MAIL_REPLY_TO leer ist)."""
    http_post, calls = _capture_post()
    send_mail(api_key="tok", to="a@example.com", subject="s", html="h", text="t", http_post=http_post)
    assert "reply_to" not in calls[0]["body"]


def test_send_mail_setzt_idempotency_key_header_wenn_angegeben():
    http_post, calls = _capture_post()
    send_mail(
        api_key="tok",
        to="a@example.com",
        subject="s",
        html="h",
        text="t",
        idempotency_key="verify-abc123",
        http_post=http_post,
    )
    assert calls[0]["headers"]["Idempotency-Key"] == "verify-abc123"


def test_send_mail_ohne_idempotency_key_kein_header():
    http_post, calls = _capture_post()
    send_mail(api_key="tok", to="a@example.com", subject="s", html="h", text="t", http_post=http_post)
    assert "Idempotency-Key" not in calls[0]["headers"]


def test_send_mail_ohne_message_id_ist_fehler():
    http_post, _ = _capture_post(response=b'{"ok": true}')
    with pytest.raises(MailError):
        send_mail(api_key="tok", to="a@example.com", subject="s", html="h", text="t", http_post=http_post)


def test_send_mail_nichtjson_antwort_ist_fehler():
    http_post, _ = _capture_post(response=b"<html>oops")
    with pytest.raises(MailError):
        send_mail(api_key="tok", to="a@example.com", subject="s", html="h", text="t", http_post=http_post)


def test_send_mail_http_fehler_wird_zu_mailerror():
    def http_post(url, headers, body, timeout_s):
        raise MailError("Resend 401: invalid_api_key")

    with pytest.raises(MailError):
        send_mail(api_key="tok", to="a@example.com", subject="s", html="h", text="t", http_post=http_post)
