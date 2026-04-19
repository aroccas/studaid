from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Depends, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from sqlalchemy.orm import selectinload
from jinja2 import Environment, FileSystemLoader
from app.config import get_settings
from app.database import init_db, get_db
from app.models import Lesson, ReviewSession, User
from app.routers.auth import get_current_user
from app.routers import lessons, review, auth, subjects, admin

settings = get_settings()
jinja_env = Environment(loader=FileSystemLoader("app/templates"))


def render_template(template_name: str, context: dict) -> str:
    template = jinja_env.get_template(template_name)
    return template.render(context, config=settings)


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.add_middleware(SessionMiddleware, secret_key=settings.session_secret)
app.include_router(auth.router)
app.include_router(lessons.router)
app.include_router(subjects.router)
app.include_router(review.router)
app.include_router(admin.router)


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if user.is_admin:
        return RedirectResponse(url="/admin", status_code=303)

    lessons_result = await db.execute(
        select(func.count(Lesson.id)).where(Lesson.user_id == user.id)
    )
    lessons_count = lessons_result.scalar() or 0

    sessions_result = await db.execute(
        select(func.count(ReviewSession.id)).where(ReviewSession.user_id == user.id)
    )
    sessions_count = sessions_result.scalar() or 0

    completed_result = await db.execute(
        select(func.count(ReviewSession.id)).where(
            ReviewSession.user_id == user.id,
            ReviewSession.status == "completed"
        )
    )
    completed_count = completed_result.scalar() or 0

    recent_result = await db.execute(
        select(Lesson)
        .where(Lesson.user_id == user.id)
        .options(selectinload(Lesson.subject))
        .order_by(Lesson.updated_at.desc())
        .limit(5)
    )
    recent_lessons = recent_result.scalars().all()

    return render_template("index.html", {
        "user": user,
        "stats": {
            "lessons_count": lessons_count,
            "sessions_count": sessions_count,
            "completed_count": completed_count,
        },
        "recent_lessons": recent_lessons,
    })


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
