import os
import tempfile

os.environ.update(
    ENV="test",
    DATABASE_URL="sqlite://",
    EMAIL_PROVIDER="memory",
    SECRET_KEY="test-key",
    UPLOAD_DIR=tempfile.mkdtemp(prefix="rayan-uploads-"),
)

import pyotp  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.db import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Role, User  # noqa: E402
from app.security import hash_password, throttle  # noqa: E402
from app.seed import seed  # noqa: E402

PASSWORD = "Correct-Horse-2026"


@pytest.fixture()
def db():
    engine = create_engine(
        "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with Session() as session:
        seed(session)
        for u in session.query(User):
            u.password_hash = hash_password(PASSWORD)
            if u.role in Role.MFA_REQUIRED:
                u.totp_secret, u.totp_enabled = pyotp.random_base32(), True
        session.commit()
        app.dependency_overrides[get_db] = lambda: session
        throttle.fails.clear()
        yield session
    app.dependency_overrides.clear()


class Client:
    """TestClient that signs in as a seeded user and sends the CSRF header."""

    def __init__(self, db):
        self.db = db
        self.http = TestClient(app)

    def login(self, email: str):
        user = self.db.query(User).filter_by(email=email).one()
        body = {"email": email, "password": PASSWORD}
        if user.totp_enabled:
            body["totp_code"] = pyotp.TOTP(user.totp_secret).now()
        r = self.http.post("/api/auth/login", json=body)
        assert r.status_code == 200, r.text
        return r

    def _h(self):
        return {"x-csrf-token": self.http.cookies.get("csrf_token", "")}

    def get(self, url, **kw):
        return self.http.get(url, **kw)

    def post(self, url, **kw):
        return self.http.post(url, headers=self._h(), **kw)

    def put(self, url, **kw):
        return self.http.put(url, headers=self._h(), **kw)

    def patch(self, url, **kw):
        return self.http.patch(url, headers=self._h(), **kw)

    def delete(self, url, **kw):
        return self.http.delete(url, headers=self._h(), **kw)


@pytest.fixture()
def as_user(db):
    def make(email: str) -> Client:
        c = Client(db)
        c.login(email)
        return c

    return make
