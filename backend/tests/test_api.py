from app.core.database import get_db


def test_health(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_not_found(client):
    response = client.get("/api/v1/missing")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "http_error"


def test_database_failure_returns_503(client):
    from sqlalchemy.exc import OperationalError

    class BrokenSession:
        def execute(self, _statement):
            raise OperationalError("SELECT 1", {}, Exception("private connection details"))

    client.app.dependency_overrides[get_db] = lambda: BrokenSession()
    response = client.get("/api/v1/health")
    assert response.status_code == 503
    assert "private" not in response.text
