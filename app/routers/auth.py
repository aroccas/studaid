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


async def require_non_admin(user: User = Depends(require_user)) -> User:
    if user.is_admin:
        raise HTTPException(status_code=403, detail="Admin access only")
    return user


async def require_admin(user: User = Depends(require_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


def render_template(template_name: str, context: dict):
    from starlette.templating import Jinja2Templates
    from app.config import get_settings
    templates = Jinja2Templates(directory="app/templates")
    context["config"] = get_settings()
    return templates.TemplateResponse(template_name, context)


async def check_admin_exists(db: AsyncSession) -> bool:
    result = await db.execute(select(User).where(User.is_admin == True))
    return result.scalar_one_or_none() is not None


@router.get("/auth/login", response_class=HTMLResponse)
async def login_page(request: Request, db: AsyncSession = Depends(get_db)):
    admin_exists = await check_admin_exists(db)
    if not admin_exists:
        return RedirectResponse(url="/auth/create-admin", status_code=303)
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

    if user.force_password_change:
        return RedirectResponse(url="/auth/change-password", status_code=303)

    if user.is_admin:
        return RedirectResponse(url="/admin", status_code=303)

    return RedirectResponse(url="/", status_code=303)


@router.get("/auth/create-admin", response_class=HTMLResponse)
async def create_admin_page(request: Request, db: AsyncSession = Depends(get_db)):
    admin_exists = await check_admin_exists(db)
    if admin_exists:
        return RedirectResponse(url="/auth/login", status_code=303)
    return render_template("auth/create_admin.html", {"request": request, "error": None})


@router.post("/auth/create-admin")
async def create_admin(request: Request, username: str = Form(max_length=50), password: str = Form(min_length=8), confirm_password: str = Form(), db: AsyncSession = Depends(get_db)):
    admin_exists = await check_admin_exists(db)
    if admin_exists:
        return RedirectResponse(url="/auth/login", status_code=303)

    username = username.strip()

    if not username or not password:
        return render_template("auth/create_admin.html", {"request": request, "error": "Username and password are required"})

    if len(password) < 8:
        return render_template("auth/create_admin.html", {"request": request, "error": "Password must be at least 8 characters"})

    if password != confirm_password:
        return render_template("auth/create_admin.html", {"request": request, "error": "Passwords do not match"})

    result = await db.execute(select(User).where(User.username == username))
    existing_user = result.scalar_one_or_none()

    if existing_user:
        return render_template("auth/create_admin.html", {"request": request, "error": "Username already taken"})

    user = User(username=username, password_hash=hash_password(password), is_admin=True)
    db.add(user)
    await db.commit()
    await db.refresh(user)

    request.session["user_id"] = user.id
    return RedirectResponse(url="/admin", status_code=303)


@router.get("/auth/change-password", response_class=HTMLResponse)
async def change_password_page(request: Request, user: User = Depends(require_user)):
    if not user.force_password_change:
        return RedirectResponse(url="/", status_code=303)
    return render_template("auth/change_password.html", {"request": request, "error": None, "user": user})


@router.post("/auth/change-password")
async def change_password(request: Request, current_password: str = Form(), new_password: str = Form(min_length=8), confirm_password: str = Form(), db: AsyncSession = Depends(get_db), user: User = Depends(require_user)):
    if not user.force_password_change:
        return RedirectResponse(url="/", status_code=303)

    if not verify_password(current_password, user.password_hash):
        return render_template("auth/change_password.html", {"request": request, "error": "Current password is incorrect", "user": user})

    if len(new_password) < 8:
        return render_template("auth/change_password.html", {"request": request, "error": "New password must be at least 8 characters", "user": user})

    if new_password != confirm_password:
        return render_template("auth/change_password.html", {"request": request, "error": "Passwords do not match", "user": user})

    user.password_hash = hash_password(new_password)
    user.force_password_change = False
    await db.commit()

    if user.is_admin:
        return RedirectResponse(url="/admin", status_code=303)

    return RedirectResponse(url="/", status_code=303)


@router.get("/auth/logout", response_class=HTMLResponse)
async def logout_page(request: Request):
    return render_template("auth/logout.html", {"request": request})


@router.post("/auth/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse(url="/auth/login", status_code=303)