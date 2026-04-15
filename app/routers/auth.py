from fastapi import APIRouter, Depends, HTTPException, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import get_db
from app.models import User
from app.utils.auth import hash_password, verify_password

router = APIRouter()


async def get_current_user(request: Request, db: AsyncSession = Depends(get_db)) -> User:
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    return user


async def require_user(request: Request, db: AsyncSession = Depends(get_db)) -> User:
    user = await get_current_user(request, db)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user


def render_template(template_name: str, context: dict):
    from starlette.templating import Jinja2Templates
    from app.config import get_settings
    templates = Jinja2Templates(directory="app/templates")
    context["config"] = get_settings()
    return templates.TemplateResponse(template_name, context)


@router.get("/auth/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return render_template("auth/login.html", {"request": request, "error": None})


@router.post("/auth/login")
async def login(request: Request, username: str = Form(max_length=50), password: str = Form(), db: AsyncSession = Depends(get_db)):
    username = username.strip()
    if not username or not password:
        return render_template("auth/login.html", {"request": request, "error": "Username and password are required"})

    result = await db.execute(select(User).where(User.username == username))
    user = result.scalar_one_or_none()

    if not user or not verify_password(password, user.password_hash):
        return render_template("auth/login.html", {"request": request, "error": "Invalid username or password"})

    request.session["user_id"] = user.id
    return RedirectResponse(url="/", status_code=303)


@router.get("/auth/register", response_class=HTMLResponse)
async def register_page(request: Request):
    return render_template("auth/register.html", {"request": request, "error": None})


@router.post("/auth/register")
async def register(request: Request, username: str = Form(max_length=50), password: str = Form(min_length=8), confirm_password: str = Form(), db: AsyncSession = Depends(get_db)):
    username = username.strip()

    if not username or not password:
        return render_template("auth/register.html", {"request": request, "error": "Username and password are required"})

    if len(password) < 8:
        return render_template("auth/register.html", {"request": request, "error": "Password must be at least 8 characters"})

    if password != confirm_password:
        return render_template("auth/register.html", {"request": request, "error": "Passwords do not match"})

    result = await db.execute(select(User).where(User.username == username))
    existing_user = result.scalar_one_or_none()

    if existing_user:
        return render_template("auth/register.html", {"request": request, "error": "Username already taken"})

    user = User(username=username, password_hash=hash_password(password))
    db.add(user)
    await db.commit()
    await db.refresh(user)

    request.session["user_id"] = user.id
    return RedirectResponse(url="/", status_code=303)


@router.get("/auth/logout", response_class=HTMLResponse)
async def logout_page(request: Request):
    return render_template("auth/logout.html", {"request": request})


@router.post("/auth/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/auth/login", status_code=303)
