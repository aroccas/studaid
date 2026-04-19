from fastapi import APIRouter, Depends, HTTPException, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete
from app.database import get_db
from app.models import User
from app.routers.auth import require_admin
from app.utils.auth import hash_password
from app.config import get_settings

settings = get_settings()

from jinja2 import Environment, FileSystemLoader
jinja_env = Environment(loader=FileSystemLoader("app/templates"))


def render_template(template_name: str, context: dict) -> str:
    template = jinja_env.get_template(template_name)
    return template.render(context, config=settings)


router = APIRouter()


@router.get("/admin", response_class=HTMLResponse)
async def admin_dashboard(request: Request, db: AsyncSession = Depends(get_db), user: User = Depends(require_admin)):
    result = await db.execute(select(User).order_by(User.created_at.desc()))
    users = result.scalars().all()

    return render_template("admin/index.html", {
        "request": request,
        "user": user,
        "users": users,
    })


@router.post("/admin/users")
async def create_user(
    request: Request,
    username: str = Form(max_length=50),
    password: str = Form(min_length=8),
    confirm_password: str = Form(),
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    username = username.strip()

    if not username or not password:
        return render_template("admin/index.html", {
            "request": request,
            "user": admin,
            "users": await get_users_list(db),
            "error": "Username and password are required",
        })

    if len(password) < 8:
        return render_template("admin/index.html", {
            "request": request,
            "user": admin,
            "users": await get_users_list(db),
            "error": "Password must be at least 8 characters",
        })

    if password != confirm_password:
        return render_template("admin/index.html", {
            "request": request,
            "user": admin,
            "users": await get_users_list(db),
            "error": "Passwords do not match",
        })

    result = await db.execute(select(User).where(User.username == username))
    existing_user = result.scalar_one_or_none()

    if existing_user:
        return render_template("admin/index.html", {
            "request": request,
            "user": admin,
            "users": await get_users_list(db),
            "error": "Username already taken",
        })

    new_user = User(
        username=username,
        password_hash=hash_password(password),
        is_admin=False,
        force_password_change=True,
    )
    db.add(new_user)
    await db.commit()

    return RedirectResponse(url="/admin", status_code=303)


@router.post("/admin/users/{user_id}/delete")
async def delete_user(
    request: Request,
    user_id: int,
    db: AsyncSession = Depends(get_db),
    admin: User = Depends(require_admin),
):
    if user_id == admin.id:
        return render_template("admin/index.html", {
            "request": request,
            "user": admin,
            "users": await get_users_list(db),
            "error": "Cannot delete your own account",
        })

    result = await db.execute(delete(User).where(User.id == user_id))
    await db.commit()

    return RedirectResponse(url="/admin", status_code=303)


async def get_users_list(db: AsyncSession):
    result = await db.execute(select(User).order_by(User.created_at.desc()))
    return result.scalars().all()