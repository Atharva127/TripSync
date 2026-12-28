import hashlib
import logging
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import update

from app.core.config import settings
from app.database import SessionLocal
from app.models import Invitation
from app.services.email import send_email

logger = logging.getLogger(__name__)

INVITE_LIFETIME = timedelta(days=7)


def hash_token(token: str) -> str:
    """Plain SHA-256 is enough here, unlike for passwords.

    The token is 256 random bits, so nobody can find it by trying likely values.
    """
    return hashlib.sha256(token.encode()).hexdigest()


def renew(invitation: Invitation) -> str:
    """Give the invitation a new token and expiry. Returns the token.

    This is the only moment the token itself is known, so it cannot be sent again.
    """
    token = secrets.token_urlsafe(32)
    invitation.token_hash = hash_token(token)
    invitation.expires_at = datetime.now(UTC) + INVITE_LIFETIME
    invitation.sent_at = None
    return token


def send_invite(
    invitation_id: UUID, email: str, token: str, inviter_name: str, trip_name: str
) -> None:
    """Send the email and record that it worked. Runs after the response is sent.

    It gets plain values and opens its own session, because the request is over.
    If the process stops before this finishes, the email is lost and sent_at stays
    empty. The owner can resend.
    """
    try:
        send_email(
            email,
            # No names here: a line break in a name is not allowed in a subject
            "You are invited to a trip on TripSync",
            f"{inviter_name} invited you to join the trip: {trip_name}\n\n"
            f"Sign in or register with this email address, then open:\n"
            f"{settings.app_url}/invite#token={token}\n\n"
            f"The link works once and expires in {INVITE_LIFETIME.days} days.",
        )
    except OSError:
        fields = {"invitation_id": invitation_id}
        logger.exception("invite email failed", extra={"fields": fields})
        return

    with SessionLocal() as db:
        db.execute(
            update(Invitation)
            # The hash too: if it was resent meanwhile, this email's link is dead
            .where(
                Invitation.id == invitation_id,
                Invitation.token_hash == hash_token(token),
            )
            .values(sent_at=datetime.now(UTC))
        )
        db.commit()
