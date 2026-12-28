import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_incomplete_smtp_settings_stop_the_app_without_printing_secrets():
    with pytest.raises(ValidationError) as error:
        Settings(_env_file=None, email_backend="smtp", smtp_password="private")
    assert "smtp_host" in str(error.value)
    assert "private" not in str(error.value)
