"""Production start-up seeding: reference data and the first accounts, never demo users."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import seed as seed_module
from app.config import Config
from app.db import Base
from app.models import MessageTemplate, Role, Room, RoutineTask, StaffProfile, User


@pytest.fixture()
def empty_db():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})  # fmt: skip
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine, expire_on_commit=False)() as session:
        yield session


def test_reference_data_without_demo_users(empty_db):
    seed_module.seed(empty_db, demo_users=False)
    assert empty_db.query(User).count() == 0
    assert empty_db.query(Room).count() == 3
    assert empty_db.query(MessageTemplate).filter_by(key="daily_task_summary").count() == 1
    assert empty_db.query(RoutineTask).count() > 30


def test_first_accounts_come_from_the_environment_and_must_change_password(empty_db, monkeypatch):
    cfg = Config(
        env="production", seed_password="Temp-Pass-For-Test-1", first_director_email=" Dir@Example.org ",
        first_director_name="Hady", first_office_email="office@example.org",
    )  # fmt: skip
    monkeypatch.setattr(seed_module, "get_config", lambda: cfg)
    seed_module.seed(empty_db, demo_users=False)
    assert seed_module.bootstrap_accounts(empty_db) == ["dir@example.org", "office@example.org"]
    director = empty_db.query(User).filter_by(email="dir@example.org").one()
    assert (
        director.role == Role.DIRECTOR and director.must_change_password and director.name == "Hady"
    )
    assert empty_db.query(StaffProfile).filter_by(user_id=director.id).one().job_title == "director"
    assert seed_module.bootstrap_accounts(empty_db) == []  # running again changes nothing
    assert empty_db.query(User).count() == 2


def test_no_accounts_are_created_when_the_variables_are_empty(empty_db, monkeypatch):
    monkeypatch.setattr(seed_module, "get_config", lambda: Config(env="production"))
    assert seed_module.bootstrap_accounts(empty_db) == []
