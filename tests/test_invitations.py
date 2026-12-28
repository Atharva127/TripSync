"""Uses live, because the background task opens its own database session."""

import re
import smtplib
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.core.config import settings
from app.database import SessionLocal, engine
from app.models import Invitation
from app.services.email import send_email
from app.services.invites import send_invite

ACCEPT = "/api/v1/invitations/accept"


@pytest.fixture
def inbox(capsys):
    """Returns a function that gives the tokens in all emails sent since last time."""
    return lambda: re.findall(
        r"https://tripsync\.test/invite#token=(\S+)", capsys.readouterr().out
    )


@pytest.fixture
def invite(live):
    def _invite(email=live.outsider.email):
        return live.as_owner.post(f"{live.url}/invitations", json={"email": email})

    return _invite


def stored() -> Invitation:
    with SessionLocal() as db:
        return db.scalars(select(Invitation)).one()


def code(response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


def test_invited_user_joins_with_the_link_from_the_email(live, invite, inbox):
    response = invite()
    assert response.status_code == 201
    [token] = inbox()
    assert token not in response.text

    accepted = live.as_outsider.post(ACCEPT, json={"token": token})

    assert accepted.status_code == 200
    assert accepted.json()["id"] == str(live.trip.id)
    members = live.as_outsider.get(f"{live.url}/members").json()
    assert str(live.outsider.id) in [member["user_id"] for member in members]


def test_only_a_hash_of_the_token_is_stored(invite, inbox):
    invite()
    [token] = inbox()
    assert token not in str(vars(stored()))


def test_email_must_match_but_case_does_not(live, invite, inbox):
    invite("OUTSIDER@example.com")
    [token] = inbox()
    wrong_person = live.as_member.post(ACCEPT, json={"token": token})
    assert code(wrong_person) == (403, "INVITE_WRONG_EMAIL")
    assert "outsider" not in wrong_person.text.lower()
    assert live.as_outsider.post(ACCEPT, json={"token": token}).status_code == 200


def test_invite_works_once(live, invite, inbox):
    invite_id = invite().json()["id"]
    [token] = inbox()
    live.as_outsider.post(ACCEPT, json={"token": token})
    again = live.as_outsider.post(ACCEPT, json={"token": token})
    assert code(again) == (409, "INVITE_USED")
    resend = live.as_owner.post(f"{live.url}/invitations/{invite_id}/resend")
    assert code(resend) == (409, "INVITE_USED")


def test_expired_invite_works_again_after_a_resend(live, invite, inbox):
    invite_id = invite().json()["id"]
    [token] = inbox()
    with SessionLocal() as db:
        db.execute(update(Invitation).values(expires_at=datetime.now(UTC)))
        db.commit()
    expired = live.as_outsider.post(ACCEPT, json={"token": token})
    assert code(expired) == (409, "INVITE_EXPIRED")

    live.as_owner.post(f"{live.url}/invitations/{invite_id}/resend")
    [new_token] = inbox()
    # The old link is dead, the new one works
    replaced = live.as_outsider.post(ACCEPT, json={"token": token})
    assert code(replaced) == (404, "NOT_FOUND")
    assert live.as_outsider.post(ACCEPT, json={"token": new_token}).status_code == 200


def test_invite_lasts_seven_days(invite):
    invite()
    remaining = stored().expires_at - datetime.now(UTC)
    assert timedelta(days=6, hours=23) < remaining <= timedelta(days=7)


def test_second_invite_points_to_the_first(invite, live):
    first = invite()
    second = invite(live.outsider.email.upper())
    assert code(second) == (409, "INVITE_EXISTS")
    details = second.json()["error"]["details"]
    assert details == {"invitation_id": first.json()["id"]}


def test_members_cannot_be_invited(live, invite, inbox):
    assert code(invite(live.member.email.upper())) == (409, "ALREADY_MEMBER")
    assert inbox() == []


def test_removed_member_can_be_invited_again(live, invite, inbox):
    invite()
    live.as_outsider.post(ACCEPT, json={"token": inbox()[0]})
    live.as_owner.delete(f"{live.url}/members/{live.outsider.id}")
    assert invite().status_code == 201
    [token] = inbox()
    assert live.as_outsider.post(ACCEPT, json={"token": token}).status_code == 200


def test_resend_through_another_trip(live, invite):
    invite_id = invite().json()["id"]
    other = live.as_outsider.post(
        "/api/v1/trips",
        json={
            "name": "Mine",
            "start_date": "2027-01-01",
            "end_date": "2027-01-02",
            "timezone": "UTC",
            "currency": "USD",
        },
    ).json()
    response = live.as_outsider.post(
        f"/api/v1/trips/{other['id']}/invitations/{invite_id}/resend"
    )
    assert response.status_code == 404


def test_failed_email_leaves_sent_at_empty(live, invite, inbox, logs, monkeypatch):
    def fail(*args):
        raise smtplib.SMTPServerDisconnected("mail server went away")

    with monkeypatch.context() as patch:
        patch.setattr("app.services.invites.send_email", fail)
        response = invite()
    # The invitation is saved, and the request did not fail
    assert response.status_code == 201
    assert stored().sent_at is None
    [entry] = [line for line in logs() if line["message"] == "invite email failed"]
    assert entry["invitation_id"] == response.json()["id"]
    assert entry["request_id"] == response.headers["x-request-id"]

    live.as_owner.post(f"{live.url}/invitations/{response.json()['id']}/resend")
    assert stored().sent_at is not None


def test_late_email_with_a_replaced_link_does_not_count_as_sent(invite, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr("app.api.v1.invitations.send_invite", lambda *args: None)
        invite()
    send_invite(stored().id, stored().email, "a token from before a resend", "A", "B")
    assert stored().sent_at is None


def test_no_database_connection_is_held_while_the_email_is_sent(invite, monkeypatch):
    in_use = []
    monkeypatch.setattr(
        "app.services.invites.send_email",
        lambda *args: in_use.append(engine.pool.checkedout()),
    )
    invite()
    assert in_use == [0]


def test_smtp_encrypts_before_signing_in(monkeypatch):
    calls = []

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            calls.append((host, port))

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def starttls(self, context):
            assert context.check_hostname
            calls.append("starttls")

        def login(self, username, password):
            calls.append("login")

        def send_message(self, message):
            calls.append((message["From"], message["To"], message["Subject"]))

    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(settings, "email_backend", "smtp")
    monkeypatch.setattr(settings, "email_from", "trips@example.com")
    monkeypatch.setattr(settings, "smtp_host", "mail.example.com")

    send_email("asha@example.com", "Hello", "Body")

    assert calls == [
        ("mail.example.com", 587),
        "starttls",
        "login",
        ("trips@example.com", "asha@example.com", "Hello"),
    ]
