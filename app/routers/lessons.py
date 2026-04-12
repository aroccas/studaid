from fastapi import APIRouter, Depends, HTTPException, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete
from app.database import get_db
from app.models import Lesson, User
from app.routers.auth import require_user
from app.config import get_settings

settings = get_settings()
from jinja2 import Environment, FileSystemLoader
jinja_env = Environment(loader=FileSystemLoader("app/templates"))


def render_template(template_name: str, context: dict) -> str:
    template = jinja_env.get_template(template_name)
    return template.render(context, config=settings)


router = APIRouter()


@router.get("/lessons", response_class=HTMLResponse)
async def list_lessons(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_user),
):
    result = await db.execute(select(Lesson).where(Lesson.user_id == user.id).order_by(Lesson.updated_at.desc()))
    lessons = result.scalars().all()
    return render_template("lessons/index.html", {"lessons": lessons, "user": user})


@router.get("/lessons/new", response_class=HTMLResponse)
async def new_lesson_form(request: Request, user: User = Depends(require_user)):
    return render_template("lessons/new.html", {"user": user})


@router.post("/lessons")
async def create_lesson(
    request: Request,
    title: str = Form(max_length=200),
    content: str = Form(),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_user),
):
    lesson = Lesson(user_id=user.id, title=title.strip(), content=content)
    db.add(lesson)
    await db.commit()
    await db.refresh(lesson)
    return RedirectResponse(url=f"/lessons/{lesson.id}", status_code=303)


@router.get("/lessons/{lesson_id}", response_class=HTMLResponse)
async def get_lesson(
    request: Request,
    lesson_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_user),
):
    result = await db.execute(select(Lesson).where(Lesson.id == lesson_id, Lesson.user_id == user.id))
    lesson = result.scalar_one_or_none()
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found")
    return render_template("lessons/detail.html", {"lesson": lesson, "user": user})


@router.get("/lessons/{lesson_id}/edit", response_class=HTMLResponse)
async def edit_lesson_form(
    request: Request,
    lesson_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_user),
):
    result = await db.execute(select(Lesson).where(Lesson.id == lesson_id, Lesson.user_id == user.id))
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
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_user),
):
    result = await db.execute(select(Lesson).where(Lesson.id == lesson_id, Lesson.user_id == user.id))
    lesson = result.scalar_one_or_none()
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found")
    lesson.title = title.strip()
    lesson.content = content
    await db.commit()
    return RedirectResponse(url=f"/lessons/{lesson_id}", status_code=303)


@router.post("/lessons/{lesson_id}/delete")
async def delete_lesson(
    request: Request,
    lesson_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(require_user),
):
    result = await db.execute(delete(Lesson).where(Lesson.id == lesson_id, Lesson.user_id == user.id))
    await db.commit()
    return RedirectResponse(url="/lessons", status_code=303)
