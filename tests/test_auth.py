import pytest
from app.models import User
from app.utils.auth import hash_password


@pytest.mark.asyncio
async def test_login_page_redirects_to_create_admin_when_no_admin(test_client, test_db):
    response = await test_client.get("/auth/login")
    assert response.status_code == 303
    assert "/auth/create-admin" in response.headers["location"]


@pytest.mark.asyncio
async def test_create_admin_page(test_client, test_db):
    response = await test_client.get("/auth/create-admin")
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_create_admin_success(test_client, test_db):
    response = await test_client.post(
        "/auth/create-admin",
        data={
            "username": "newadmin",
            "password": "password123",
            "confirm_password": "password123",
        },
    )
    assert response.status_code == 303
    assert response.headers["location"] == "/admin"


@pytest.mark.asyncio
async def test_create_admin_password_mismatch(test_client, test_db):
    response = await test_client.post(
        "/auth/create-admin",
        data={
            "username": "newadmin",
            "password": "password123",
            "confirm_password": "differentpassword",
        },
    )
    assert response.status_code == 200
    assert "Passwords do not match" in response.text


@pytest.mark.asyncio
async def test_create_admin_short_password(test_client, test_db):
    response = await test_client.post(
        "/auth/create-admin",
        data={
            "username": "newadmin",
            "password": "short",
            "confirm_password": "short",
        },
    )
    assert response.status_code == 422


@pytest.mark.asyncio
async def test_login_success(test_client, test_db):
    admin = User(username="admin", password_hash=hash_password("password123"), is_admin=True)
    test_db.add(admin)
    await test_db.commit()

    response = await test_client.post(
        "/auth/login",
        data={"username": "admin", "password": "password123"},
    )
    assert response.status_code == 303


@pytest.mark.asyncio
async def test_login_invalid_credentials(test_client, test_db):
    admin = User(username="admin", password_hash=hash_password("password123"), is_admin=True)
    test_db.add(admin)
    await test_db.commit()

    response = await test_client.post(
        "/auth/login",
        data={"username": "admin", "password": "wrongpassword"},
    )
    assert response.status_code == 200
    assert "Invalid username or password" in response.text


@pytest.mark.asyncio
async def test_logout(test_client, test_db):
    response = await test_client.post("/auth/logout")
    assert response.status_code == 303
    assert "/auth/login" in response.headers["location"]