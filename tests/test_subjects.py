import pytest
from app.models import Subject, User, SubjectShare


@pytest.mark.asyncio
async def test_list_subjects_requires_auth(test_client, test_db):
    response = await test_client.get("/subjects")
    assert response.status_code == 303
    assert "/auth/login" in response.headers["location"]


@pytest.mark.asyncio
async def test_list_subjects_shows_owned_and_shared(client_logged_in, test_user, test_db):
    subject1 = Subject(user_id=test_user.id, name="Owned Subject")
    test_db.add(subject1)

    other_user = User(username="other", password_hash="$2b$12$LQv8f8EULqxuFbqCqK1eXe")
    test_db.add(other_user)
    await test_db.commit()

    shared_subject = Subject(user_id=other_user.id, name="Shared Subject")
    test_db.add(shared_subject)
    await test_db.commit()
    await test_db.refresh(shared_subject)

    share = SubjectShare(subject_id=shared_subject.id, shared_with_user_id=test_user.id)
    test_db.add(share)
    await test_db.commit()

    response = await client_logged_in.get("/subjects")
    assert response.status_code == 200
    assert "Owned Subject" in response.text
    assert "Shared Subject" in response.text


@pytest.mark.asyncio
async def test_create_subject(client_logged_in, test_user, test_db):
    response = await client_logged_in.post(
        "/subjects/new",
        data={"subject": "New Test Subject"},
    )
    assert response.status_code == 303

    result = await test_db.execute(
        Subject.__table__.select().where(Subject.name == "New Test Subject")
    )
    subject = result.first()
    assert subject is not None


@pytest.mark.asyncio
async def test_create_duplicate_subject_fails(client_logged_in, test_user, test_db):
    subject = Subject(user_id=test_user.id, name="Duplicate Subject")
    test_db.add(subject)
    await test_db.commit()

    response = await client_logged_in.post(
        "/subjects/new",
        data={"subject": "Duplicate Subject"},
    )
    assert response.status_code == 303


@pytest.mark.asyncio
async def test_view_subject(client_logged_in, test_user, test_db):
    subject = Subject(user_id=test_user.id, name="Test Subject")
    test_db.add(subject)
    await test_db.commit()
    await test_db.refresh(subject)

    response = await client_logged_in.get(f"/subjects/{subject.id}")
    assert response.status_code == 200
    assert "Test Subject" in response.text


@pytest.mark.asyncio
async def test_view_subject_not_found_for_unshared(client_logged_in, test_user, test_db):
    other_user = User(username="otheruser2", password_hash="$2b$12$LQv8f8EULqxuFbqCqK1eXe")
    test_db.add(other_user)
    await test_db.commit()

    subject = Subject(user_id=other_user.id, name="Other Subject")
    test_db.add(subject)
    await test_db.commit()
    await test_db.refresh(subject)

    response = await client_logged_in.get(f"/subjects/{subject.id}")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_share_subject(client_logged_in, test_user, test_db):
    subject = Subject(user_id=test_user.id, name="Shareable Subject")
    test_db.add(subject)
    await test_db.commit()
    await test_db.refresh(subject)

    other_user = User(username="sharetarget", password_hash="$2b$12$LQv8f8EULqxuFbqCqK1eXe")
    test_db.add(other_user)
    await test_db.commit()

    response = await client_logged_in.post(
        f"/subjects/{subject.id}/share",
        data={"username": "sharetarget"},
    )
    assert response.status_code == 303