import pytest
from app.models import Lesson, Subject, User


@pytest.mark.asyncio
async def test_view_lesson(client_logged_in, test_user, test_db):
    subject = Subject(user_id=test_user.id, name="Test Subject")
    test_db.add(subject)
    await test_db.commit()
    await test_db.refresh(subject)

    lesson = Lesson(
        user_id=test_user.id,
        subject_id=subject.id,
        title="Test Lesson",
        content="Test content for the lesson",
    )
    test_db.add(lesson)
    await test_db.commit()
    await test_db.refresh(lesson)

    response = await client_logged_in.get(f"/lessons/{lesson.id}")
    assert response.status_code == 200
    assert "Test Lesson" in response.text
    assert "Test content for the lesson" in response.text


@pytest.mark.asyncio
async def test_view_lesson_not_found(client_logged_in, test_user, test_db):
    response = await client_logged_in.get("/lessons/99999")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_edit_lesson_form(client_logged_in, test_user, test_db):
    subject = Subject(user_id=test_user.id, name="Test Subject")
    test_db.add(subject)
    await test_db.commit()
    await test_db.refresh(subject)

    lesson = Lesson(
        user_id=test_user.id,
        subject_id=subject.id,
        title="Original Title",
        content="Original content",
    )
    test_db.add(lesson)
    await test_db.commit()
    await test_db.refresh(lesson)

    response = await client_logged_in.get(f"/lessons/{lesson.id}/edit")
    assert response.status_code == 200
    assert "Original Title" in response.text


@pytest.mark.asyncio
async def test_update_lesson(client_logged_in, test_user, test_db):
    subject = Subject(user_id=test_user.id, name="Test Subject")
    test_db.add(subject)
    await test_db.commit()
    await test_db.refresh(subject)

    lesson = Lesson(
        user_id=test_user.id,
        subject_id=subject.id,
        title="Original Title",
        content="Original content",
    )
    test_db.add(lesson)
    await test_db.commit()
    await test_db.refresh(lesson)

    response = await client_logged_in.post(
        f"/lessons/{lesson.id}/edit",
        data={
            "title": "Updated Title",
            "content": "Updated content",
            "review_points": "Key points",
        },
    )
    assert response.status_code == 303

    await test_db.refresh(lesson)
    assert lesson.title == "Updated Title"
    assert lesson.content == "Updated content"


@pytest.mark.asyncio
async def test_delete_lesson(client_logged_in, test_user, test_db):
    subject = Subject(user_id=test_user.id, name="Test Subject")
    test_db.add(subject)
    await test_db.commit()
    await test_db.refresh(subject)

    lesson = Lesson(
        user_id=test_user.id,
        subject_id=subject.id,
        title="To Be Deleted",
        content="Content",
    )
    test_db.add(lesson)
    await test_db.commit()
    await test_db.refresh(lesson)

    response = await client_logged_in.post(f"/lessons/{lesson.id}/delete")
    assert response.status_code == 303

    result = await test_db.execute(
        Lesson.__table__.select().where(Lesson.id == lesson.id)
    )
    assert result.first() is None


@pytest.mark.asyncio
async def test_cannot_edit_other_users_lesson(client_logged_in, test_user, test_db):
    other_user = User(username="other", password_hash="$2b$12$LQv8f8EULqxuFbqCqK1eXe")
    test_db.add(other_user)
    await test_db.commit()

    subject = Subject(user_id=other_user.id, name="Other Subject")
    test_db.add(subject)
    await test_db.commit()
    await test_db.refresh(subject)

    lesson = Lesson(
        user_id=other_user.id,
        subject_id=subject.id,
        title="Other User Lesson",
        content="Content",
    )
    test_db.add(lesson)
    await test_db.commit()
    await test_db.refresh(lesson)

    response = await client_logged_in.get(f"/lessons/{lesson.id}/edit")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_create_lesson_in_subject(client_logged_in, test_user, test_db):
    subject = Subject(user_id=test_user.id, name="Test Subject")
    test_db.add(subject)
    await test_db.commit()
    await test_db.refresh(subject)

    response = await client_logged_in.post(
        f"/subjects/{subject.id}/new",
        data={
            "title": "New Lesson",
            "content": "Lesson content",
            "review_points": "Important points",
        },
    )
    assert response.status_code == 303

    result = await test_db.execute(
        Lesson.__table__.select().where(Lesson.title == "New Lesson")
    )
    lesson = result.first()
    assert lesson is not None
    assert lesson.content == "Lesson content"