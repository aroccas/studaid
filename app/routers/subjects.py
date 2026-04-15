from fastapi import APIRouter, Depends, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from app.database import get_db
from app.models import Lesson, User, Subject
from app.routers.auth import require_user
from app.config import get_settings

settings = get_settings()
from jinja2 import Environment, FileSystemLoader
jinja_env = Environment(loader=FileSystemLoader("app/templates"))


def render_template(template_name: str, context: dict) -> str:
    template = jinja_env.get_template(template_name)
    return template.render(context, config=settings)


router = APIRouter()


@router.get("/subjects", response_class=HTMLResponse)
async def list_subjects(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_user),
):
    result = await db.execute(
        select(Subject, func.count(Lesson.id).label("lesson_count"))
        .outerjoin(Lesson, Subject.id == Lesson.subject_id)
        .where(Subject.user_id == user.id)
        .group_by(Subject.id)
        .order_by(Subject.name)
    )
    subjects = result.all()
    return render_template("subjects/index.html", {"subjects": subjects, "user": user})


@router.post("/subjects/new")
async def create_subject(
    request: Request,
    subject: str = Form(max_length=100),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_user),
):
    existing = await db.execute(
        select(Subject).where(Subject.user_id == user.id, Subject.name == subject.strip())
    )
    if existing.scalar_one_or_none():
        return RedirectResponse(url="/subjects", status_code=303)

    new_subject = Subject(user_id=user.id, name=subject.strip())
    db.add(new_subject)
    await db.commit()
    return RedirectResponse(url="/subjects", status_code=303)


@router.get("/subjects/{subject}", response_class=HTMLResponse)
async def view_subject(
    request: Request,
    subject: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_user),
):
    result = await db.execute(
        select(Subject).where(Subject.user_id == user.id, Subject.name == subject)
    )
    subject_obj = result.scalar_one_or_none()
    if not subject_obj:
        raise HTTPException(status_code=404, detail="Subject not found")

    lessons_result = await db.execute(
        select(Lesson)
        .where(Lesson.user_id == user.id, Lesson.subject_id == subject_obj.id)
        .order_by(Lesson.updated_at.desc())
    )
    lessons = lessons_result.scalars().all()
    return render_template("subjects/view.html", {"subject": subject_obj, "lessons": lessons, "user": user})


@router.get("/subjects/{subject}/new", response_class=HTMLResponse)
async def new_lesson_in_subject_form(
    request: Request,
    subject: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_user),
):
    result = await db.execute(
        select(Subject).where(Subject.user_id == user.id, Subject.name == subject)
    )
    subject_obj = result.scalar_one_or_none()
    if not subject_obj:
        raise HTTPException(status_code=404, detail="Subject not found")
    return render_template("lessons/new.html", {"user": user, "subject": subject_obj})


@router.post("/subjects/{subject}/new")
async def create_lesson_in_subject(
    request: Request,
    subject: str,
    title: str = Form(max_length=200),
    content: str = Form(),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_user),
):
    result = await db.execute(
        select(Subject).where(Subject.user_id == user.id, Subject.name == subject)
    )
    subject_obj = result.scalar_one_or_none()
    if not subject_obj:
        raise HTTPException(status_code=404, detail="Subject not found")

    lesson = Lesson(user_id=user.id, subject_id=subject_obj.id, title=title.strip(), content=content)
    db.add(lesson)
    await db.commit()
    await db.refresh(lesson)
    return RedirectResponse(url=f"/lessons/{lesson.id}", status_code=303)
