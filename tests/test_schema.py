import pytest
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_schema_returns_200_and_paths():
    client = APIClient()
    resp = client.get("/api/schema/")
    assert resp.status_code == 200
    data = resp.data
    assert "paths" in data
    assert isinstance(data["paths"], dict)


@pytest.mark.django_db
def test_schema_includes_representative_endpoints():
    client = APIClient()
    resp = client.get("/api/schema/")
    assert resp.status_code == 200
    paths = resp.data["paths"]
    for path in (
        "/api/v1/auth/login/",
        "/api/v1/businesses/",
        "/api/v1/services/{id}/slots/",
        "/api/v1/appointments/",
        "/api/v1/admin/appointments/",
        "/api/v1/admin/stats/",
    ):
        assert path in paths, path


@pytest.mark.django_db
def test_schema_security_scheme_jwt_auth():
    client = APIClient()
    resp = client.get("/api/schema/")
    assert resp.status_code == 200
    schemes = resp.data["components"]["securitySchemes"]
    assert "jwtAuth" in schemes


@pytest.mark.django_db
def test_schema_contains_required_tags():
    client = APIClient()
    resp = client.get("/api/schema/")
    assert resp.status_code == 200
    data = resp.data
    operations = []
    tags = set()
    for path_item in data["paths"].values():
        for method, operation in path_item.items():
            if method.lower() not in {"get", "post", "put", "patch", "delete", "head", "options"}:
                continue
            if not isinstance(operation, dict):
                continue
            operations.append(operation)
            assert "tags" in operation and operation["tags"], "operation missing tag"
            assert operation.get("summary"), "operation missing summary"
            tags.update(operation["tags"])
    required = {
        "Authentication",
        "Business",
        "Service",
        "Scheduling",
        "Availability",
        "Appointment",
        "Admin",
    }
    assert required.issubset(tags)
    assert len(operations) > 0


@pytest.mark.django_db
def test_schema_publicly_accessible_without_auth():
    client = APIClient()
    resp = client.get("/api/schema/")
    assert resp.status_code == 200


@pytest.mark.django_db
def test_docs_and_redoc_return_200():
    client = APIClient()
    assert client.get("/api/docs/").status_code == 200
    assert client.get("/api/redoc/").status_code == 200