import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient

User = get_user_model()


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def client():
    return APIClient()


@pytest.fixture
def superuser():
    return User.objects.create_superuser(
        email="admin@test.com", password="pass12345", full_name="Admin"
    )


@pytest.fixture
def normal_user():
    return User.objects.create_user(
        email="user@test.com", password="pass12345", full_name="User"
    )


@pytest.mark.django_db
def test_register_success(client):
    resp = client.post(
        "/api/v1/auth/register/",
        {"email": "new@test.com", "full_name": "New User", "password": "pass12345"},
        format="json",
    )
    assert resp.status_code == 201
    user = User.objects.get(email="new@test.com")
    assert user.role == "customer"
    assert user.is_staff is False


@pytest.mark.django_db
def test_duplicate_email(client):
    payload = {"email": "dup@test.com", "full_name": "U", "password": "pass12345"}
    client.post("/api/v1/auth/register/", payload, format="json")
    resp = client.post("/api/v1/auth/register/", payload, format="json")
    assert resp.status_code == 400


@pytest.mark.django_db
def test_register_ignores_role_and_is_staff(client):
    resp = client.post(
        "/api/v1/auth/register/",
        {
            "email": "role@test.com",
            "full_name": "Role User",
            "password": "pass12345",
            "role": "owner",
            "is_staff": True,
        },
        format="json",
    )
    assert resp.status_code == 201
    user = User.objects.get(email="role@test.com")
    assert user.role == "customer"
    assert user.is_staff is False


@pytest.mark.django_db
def test_login_success(client, normal_user):
    resp = client.post(
        "/api/v1/auth/login/",
        {"email": "user@test.com", "password": "pass12345"},
        format="json",
    )
    assert resp.status_code == 200
    assert "access" in resp.data
    assert "refresh" in resp.data


@pytest.mark.django_db
def test_token_refresh(client, normal_user):
    login_resp = client.post(
        "/api/v1/auth/login/",
        {"email": "user@test.com", "password": "pass12345"},
        format="json",
    )
    refresh = login_resp.data["refresh"]
    resp = client.post(
        "/api/v1/auth/token/refresh/", {"refresh": refresh}, format="json"
    )
    assert resp.status_code == 200
    assert "access" in resp.data


@pytest.mark.django_db
def test_logout_blacklists_refresh(client, normal_user):
    login_resp = client.post(
        "/api/v1/auth/login/",
        {"email": "user@test.com", "password": "pass12345"},
        format="json",
    )
    refresh = login_resp.data["refresh"]
    access = login_resp.data["access"]
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    logout_resp = client.post(
        "/api/v1/auth/logout/", {"refresh": refresh}, format="json"
    )
    assert logout_resp.status_code == 200
    refresh_resp = client.post(
        "/api/v1/auth/token/refresh/", {"refresh": refresh}, format="json"
    )
    assert refresh_resp.status_code == 401


@pytest.mark.django_db
def test_no_or_invalid_token(client):
    resp = client.get("/api/v1/auth/me/")
    assert resp.status_code == 401
    client.credentials(HTTP_AUTHORIZATION="Bearer bogus.token.value")
    resp = client.get("/api/v1/auth/me/")
    assert resp.status_code == 401


@pytest.mark.django_db
def test_change_password(client, normal_user):
    login_resp = client.post(
        "/api/v1/auth/login/",
        {"email": "user@test.com", "password": "pass12345"},
        format="json",
    )
    access = login_resp.data["access"]
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    resp = client.post(
        "/api/v1/auth/change-password/",
        {"current_password": "pass12345", "new_password": "newpass12345"},
        format="json",
    )
    assert resp.status_code == 200
    resp = client.post(
        "/api/v1/auth/change-password/",
        {"current_password": "wrongpass", "new_password": "anotherpass12345"},
        format="json",
    )
    assert resp.status_code == 400


@pytest.mark.django_db
def test_profile_update(client, normal_user):
    login_resp = client.post(
        "/api/v1/auth/login/",
        {"email": "user@test.com", "password": "pass12345"},
        format="json",
    )
    access = login_resp.data["access"]
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    resp = client.patch(
        "/api/v1/auth/me/",
        {
            "full_name": "Updated Name",
            "phone": "09120000000",
            "email": "changed@test.com",
            "role": "owner",
        },
        format="json",
    )
    assert resp.status_code == 200
    normal_user.refresh_from_db()
    assert normal_user.full_name == "Updated Name"
    assert normal_user.phone == "09120000000"
    assert normal_user.email == "user@test.com"
    assert normal_user.role == "customer"


@pytest.mark.django_db
def test_admin_user_list_and_role_change(client, superuser, normal_user):
    login_resp = client.post(
        "/api/v1/auth/login/",
        {"email": "admin@test.com", "password": "pass12345"},
        format="json",
    )
    access = login_resp.data["access"]
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    list_resp = client.get("/api/v1/admin/users/")
    assert list_resp.status_code == 200
    role_resp = client.patch(
        f"/api/v1/admin/users/{normal_user.pk}/role/",
        {"role": "owner"},
        format="json",
    )
    assert role_resp.status_code == 200
    normal_user.refresh_from_db()
    assert normal_user.role == "owner"

    # normal user gets 403
    nlogin = client.post(
        "/api/v1/auth/login/",
        {"email": "user@test.com", "password": "pass12345"},
        format="json",
    )
    # user password may have changed? no. But role changed to owner, login still works
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {nlogin.data['access']}")
    assert client.get("/api/v1/admin/users/").status_code == 403
    assert (
        client.patch(
            f"/api/v1/admin/users/{normal_user.pk}/role/", {"role": "customer"}, format="json"
        ).status_code
        == 403
    )