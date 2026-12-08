import pytest
from django.contrib.auth import get_user_model

User = get_user_model()


@pytest.fixture
def user_factory(db):
    """Factory for creating test users."""

    def create_user(phone_number="09121234567", password="testpass123", **kwargs):  # noqa: S107
        return User.objects.create_user(
            phone_number=phone_number,
            password=password,
            **kwargs,
        )

    return create_user


@pytest.fixture
def user(user_factory):
    """A default test user."""
    return user_factory()
