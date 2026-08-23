import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import Settings, get_settings
from app.db import Base, get_db
from app.main import create_app
from app.services import noaa

DEVICE_ID = "test-device-0001"


def make_test_settings(**overrides) -> Settings:
    defaults = dict(
        anthropic_api_key="test-key",
        anthropic_model="claude-test",
        advisor_daily_limit=3,
        noaa_max_station_km=50.0,
    )
    defaults.update(overrides)
    return Settings(_env_file=None, **defaults)


@pytest.fixture()
def test_settings() -> Settings:
    return make_test_settings()


@pytest.fixture()
def client(test_settings):
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(bind=engine)
    TestSession = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    with TestClient(app) as c:
        c.headers["X-Device-ID"] = DEVICE_ID
        yield c
    engine.dispose()


@pytest.fixture(autouse=True)
def clear_noaa_station_cache():
    noaa._station_cache.clear()
    yield
    noaa._station_cache.clear()
