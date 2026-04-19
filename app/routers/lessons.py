from fastapi import APIRouter, Depends, HTTPException, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete, or_
from sqlalchemy.orm import selectinload
from app.database import get_db
from app.models import Lesson, User, ReviewSession, Question, Subject, SubjectShare
from app.routers.auth import get_current_user
from app.config import get_settings

settings = get_settings()
from jinja2 import Environment, FileSystemLoader
jinja_env = Environment(loader=FileSystemLoader("app/templates"))


def render_template(template_name: str, context: dict) -> str:
    template = jinja_env.get_template(template_name)
    return template.render(context, config=settings)


router = APIRouter()


@router.get("/lessons", response_class=HTMLResponse)
async def list_lessons(request: Request):
    return RedirectResponse(url="/subjects", status_code=303)


@router.get("/lessons/new", response_class=HTMLResponse)
async def new_lesson_form(request: Request):
    return RedirectResponse(url="/subjects", status_code=303)


@router.post("/lessons")
async def create_lesson(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    user = await get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if user.is_admin:
        return RedirectResponse(url="/admin", status_code=303)
    return RedirectResponse(url="/subjects", status_code=303)


@router.get("/lessons/{lesson_id}", response_class=HTMLResponse)
async def get_lesson(
    request: Request,
    lesson_id: int,
    db: AsyncSession = Depends(get_db),
):
    user = await get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if user.is_admin:
        return RedirectResponse(url="/admin", status_code=303)
    accessible_subquery = select(Subject.id).where(
        or_(
            Subject.user_id == user.id,
            Subject.id.in_(select(SubjectShare.subject_id).where(SubjectShare.shared_with_user_id == user.id))
        )
    )

    result = await db.execute(
        select(Lesson)
        .where(
            Lesson.id == lesson_id,
            or_(
                Lesson.user_id == user.id,
                Lesson.subject_id.in_(accessible_subquery)
            )
        )
        .options(selectinload(Lesson.subject), selectinload(Lesson.review_sessions).selectinload(ReviewSession.questions).selectinload(Question.answers))
    )
    lesson = result.scalar_one_or_none()
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found")

    is_owner = lesson.user_id == user.id

    reviews_data = []
    for session in lesson.review_sessions:
        if session.status == "completed":
            correct_count = sum(1 for q in session.questions for a in q.answers if a.is_correct)
            total_count = len(session.questions)
            reviews_data.append({
                "id": session.id,
                "completed_at": session.completed_at,
                "correct_count": correct_count,
                "total_count": total_count,
                "question_count": session.question_count,
            })

    reviews_data.sort(key=lambda x: x["completed_at"] or "", reverse=True)

    return render_template("lessons/detail.html", {
        "lesson": lesson,
        "reviews": reviews_data,
        "user": user,
        "is_owner": is_owner,
    })


@router.get("/lessons/{lesson_id}/edit", response_class=HTMLResponse)
async def edit_lesson_form(
    request: Request,
    lesson_id: int,
    db: AsyncSession = Depends(get_db),
):
    user = await get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if user.is_admin:
        return RedirectResponse(url="/admin", status_code=303)
    result = await db.execute(
        select(Lesson)
        .where(Lesson.id == lesson_id, Lesson.user_id == user.id)
        .options(selectinload(Lesson.subject))
    )
    lesson = result.scalar_one_or_none()
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found")
    return render_template("lessons/edit.html", {"lesson": lesson, "user": user})


@router.post("/lessons/{lesson_id}/edit")
async def update_lesson(
    request: Request,
    lesson_id: int,
    title: str = Form(max_length=200),
    content: str = Form(),
    review_points: str = Form(default=""),
    db: AsyncSession = Depends(get_db),
):
    user = await get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if user.is_admin:
        return RedirectResponse(url="/admin", status_code=303)
    result = await db.execute(select(Lesson).where(Lesson.id == lesson_id, Lesson.user_id == user.id))
    lesson = result.scalar_one_or_none()
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found")
    lesson.title = title.strip()
    lesson.content = content
    lesson.review_points = review_points.strip() if review_points else None
    await db.commit()
    return RedirectResponse(url=f"/lessons/{lesson_id}", status_code=303)


@router.post("/lessons/{lesson_id}/delete")
async def delete_lesson(
    request: Request,
    lesson_id: int,
    db: AsyncSession = Depends(get_db),
):
    user = await get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if user.is_admin:
        return RedirectResponse(url="/admin", status_code=303)
    result = await db.execute(delete(Lesson).where(Lesson.id == lesson_id, Lesson.user_id == user.id))
    await db.commit()
    return RedirectResponse(url="/subjects", status_code=303)
