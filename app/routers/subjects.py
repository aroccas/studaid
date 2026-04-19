from fastapi import APIRouter, Depends, Request, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, or_, delete, sql
from app.database import get_db
from app.models import Lesson, User, Subject, SubjectShare
from app.routers.auth import get_current_user
from app.config import get_settings

settings = get_settings()
from jinja2 import Environment, FileSystemLoader
jinja_env = Environment(loader=FileSystemLoader("app/templates"))


def render_template(template_name: str, context: dict) -> str:
    template = jinja_env.get_template(template_name)
    return template.render(context, config=settings)


async def get_accessible_subject_ids(db: AsyncSession, user_id: int) -> list[int]:
    owned = select(Subject.id).where(Subject.user_id == user_id)
    shared = select(SubjectShare.subject_id).where(SubjectShare.shared_with_user_id == user_id)
    result = await db.execute(select(Subject.id).where(or_(Subject.user_id == user_id, Subject.id.in_(shared))))
    return [row[0] for row in result.all()]


async def get_subject_by_name_or_404(db: AsyncSession, subject_name: str, user_id: int) -> Subject | None:
    accessible_ids = await get_accessible_subject_ids(db, user_id)
    if not accessible_ids:
        return None
    result = await db.execute(
        select(Subject).where(Subject.name == subject_name, Subject.id.in_(accessible_ids))
    )
    return result.scalar_one_or_none()


async def get_subject_by_id_or_404(db: AsyncSession, subject_id: int, user_id: int) -> Subject | None:
    accessible_ids = await get_accessible_subject_ids(db, user_id)
    if subject_id not in accessible_ids:
        return None
    result = await db.execute(select(Subject).where(Subject.id == subject_id))
    return result.scalar_one_or_none()


async def can_edit_subject(db: AsyncSession, subject_id: int, user_id: int) -> bool:
    result = await db.execute(
        select(Subject).where(Subject.id == subject_id, Subject.user_id == user_id)
    )
    return result.scalar_one_or_none() is not None


router = APIRouter()


@router.get("/subjects", response_class=HTMLResponse)
async def list_subjects(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    user = await get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if user.is_admin:
        return RedirectResponse(url="/admin", status_code=303)
    result = await db.execute(
        select(Subject, func.count(Lesson.id).label("lesson_count"), sql.expression.true().label("is_owner"))
        .outerjoin(Lesson, Subject.id == Lesson.subject_id)
        .where(Subject.user_id == user.id)
        .group_by(Subject.id)
        .order_by(Subject.name)
    )
    owned = result.all()

    shared_result = await db.execute(
        select(Subject, func.count(Lesson.id).label("lesson_count"), sql.expression.false().label("is_owner"))
        .select_from(Subject)
        .join(SubjectShare, Subject.id == SubjectShare.subject_id)
        .outerjoin(Lesson, Subject.id == Lesson.subject_id)
        .where(SubjectShare.shared_with_user_id == user.id)
        .group_by(Subject.id)
        .order_by(Subject.name)
    )
    shared = shared_result.all()

    all_subjects = [(s, lc, ow) for s, lc, ow in owned] + [(s, lc, ow) for s, lc, ow in shared]
    return render_template("subjects/index.html", {"subjects": all_subjects, "user": user})


@router.post("/subjects/new")
async def create_subject(
    request: Request,
    subject: str = Form(max_length=100),
    db: AsyncSession = Depends(get_db),
):
    user = await get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if user.is_admin:
        return RedirectResponse(url="/admin", status_code=303)
    existing = await db.execute(
        select(Subject).where(Subject.user_id == user.id, Subject.name == subject.strip())
    )
    if existing.scalar_one_or_none():
        return RedirectResponse(url="/subjects", status_code=303)

    new_subject = Subject(user_id=user.id, name=subject.strip())
    db.add(new_subject)
    await db.commit()
    return RedirectResponse(url="/subjects", status_code=303)


@router.get("/subjects/shared", response_class=HTMLResponse)
async def list_shared_subjects(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    user = await get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if user.is_admin:
        return RedirectResponse(url="/admin", status_code=303)
    result = await db.execute(
        select(Subject, func.count(Lesson.id).label("lesson_count"), sql.expression.false().label("is_owner"))
        .select_from(Subject)
        .join(SubjectShare, Subject.id == SubjectShare.subject_id)
        .outerjoin(Lesson, Subject.id == Lesson.subject_id)
        .where(SubjectShare.shared_with_user_id == user.id)
        .group_by(Subject.id)
        .order_by(Subject.name)
    )
    shared = result.all()
    return render_template("subjects/shared.html", {"subjects": shared, "user": user})


@router.get("/subjects/{subject_id}", response_class=HTMLResponse)
async def view_subject(
    request: Request,
    subject_id: int,
    db: AsyncSession = Depends(get_db),
):
    user = await get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if user.is_admin:
        return RedirectResponse(url="/admin", status_code=303)
    subject_obj = await get_subject_by_id_or_404(db, subject_id, user.id)
    if not subject_obj:
        raise HTTPException(status_code=404, detail="Subject not found")

    is_owner = subject_obj.user_id == user.id

    lessons_result = await db.execute(
        select(Lesson)
        .where(Lesson.subject_id == subject_obj.id)
        .order_by(Lesson.updated_at.desc())
    )
    lessons = lessons_result.scalars().all()
    return render_template("subjects/view.html", {"subject": subject_obj, "lessons": lessons, "user": user, "is_owner": is_owner})


@router.get("/subjects/{subject_id}/new", response_class=HTMLResponse)
async def new_lesson_in_subject_form(
    request: Request,
    subject_id: int,
    db: AsyncSession = Depends(get_db),
):
    user = await get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if user.is_admin:
        return RedirectResponse(url="/admin", status_code=303)
    subject_obj = await get_subject_by_id_or_404(db, subject_id, user.id)
    if not subject_obj:
        raise HTTPException(status_code=404, detail="Subject not found")
    return render_template("lessons/new.html", {"user": user, "subject": subject_obj})


@router.post("/subjects/{subject_id}/new")
async def create_lesson_in_subject(
    request: Request,
    subject_id: int,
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
    subject_obj = await get_subject_by_id_or_404(db, subject_id, user.id)
    if not subject_obj:
        raise HTTPException(status_code=404, detail="Subject not found")

    lesson = Lesson(user_id=user.id, subject_id=subject_obj.id, title=title.strip(), content=content, review_points=review_points.strip() if review_points else None)
    db.add(lesson)
    await db.commit()
    await db.refresh(lesson)
    return RedirectResponse(url=f"/lessons/{lesson.id}", status_code=303)


@router.get("/subjects/{subject_id}/shares", response_class=HTMLResponse)
async def list_subject_shares(
    request: Request,
    subject_id: int,
    db: AsyncSession = Depends(get_db),
):
    user = await get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if user.is_admin:
        return RedirectResponse(url="/admin", status_code=303)
    subject_obj = await get_subject_by_id_or_404(db, subject_id, user.id)
    if not subject_obj:
        raise HTTPException(status_code=404, detail="Subject not found")

    is_owner = await can_edit_subject(db, subject_obj.id, user.id)
    if not is_owner:
        raise HTTPException(status_code=403, detail="Only the owner can view shares")

    shares_result = await db.execute(
        select(SubjectShare, User)
        .join(User, SubjectShare.shared_with_user_id == User.id)
        .where(SubjectShare.subject_id == subject_obj.id)
    )
    shares = shares_result.all()
    return render_template("subjects/shares.html", {"subject": subject_obj, "shares": shares, "user": user})


@router.post("/subjects/{subject_id}/share")
async def share_subject(
    request: Request,
    subject_id: int,
    username: str = Form(),
    db: AsyncSession = Depends(get_db),
):
    user = await get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if user.is_admin:
        return RedirectResponse(url="/admin", status_code=303)
    subject_obj = await get_subject_by_id_or_404(db, subject_id, user.id)
    if not subject_obj:
        raise HTTPException(status_code=404, detail="Subject not found")

    is_owner = await can_edit_subject(db, subject_obj.id, user.id)
    if not is_owner:
        raise HTTPException(status_code=403, detail="Only the owner can share")

    target_user_result = await db.execute(select(User).where(User.username == username.strip()))
    target_user = target_user_result.scalar_one_or_none()
    if not target_user:
        return RedirectResponse(url=f"/subjects/{subject_obj.id}/shares", status_code=303)

    if target_user.id == user.id:
        return RedirectResponse(url=f"/subjects/{subject_obj.id}/shares", status_code=303)

    existing = await db.execute(
        select(SubjectShare).where(
            SubjectShare.subject_id == subject_obj.id,
            SubjectShare.shared_with_user_id == target_user.id
        )
    )
    if existing.scalar_one_or_none():
        return RedirectResponse(url=f"/subjects/{subject_obj.id}/shares", status_code=303)

    share = SubjectShare(subject_id=subject_obj.id, shared_with_user_id=target_user.id)
    db.add(share)
    await db.commit()
    return RedirectResponse(url=f"/subjects/{subject_obj.id}/shares", status_code=303)


@router.post("/subjects/{subject_id}/unshare/{user_id}")
async def unshare_subject(
    request: Request,
    subject_id: int,
    user_id: int,
    db: AsyncSession = Depends(get_db),
):
    user = await get_current_user(request, db)
    if not user:
        return RedirectResponse(url="/auth/login", status_code=303)
    if user.is_admin:
        return RedirectResponse(url="/admin", status_code=303)
    subject_obj = await get_subject_by_id_or_404(db, subject_id, user.id)
    if not subject_obj:
        raise HTTPException(status_code=404, detail="Subject not found")

    is_owner = await can_edit_subject(db, subject_obj.id, user.id)
    if not is_owner:
        raise HTTPException(status_code=403, detail="Only the owner can unshare")

    await db.execute(
        delete(SubjectShare).where(
            SubjectShare.subject_id == subject_obj.id,
            SubjectShare.shared_with_user_id == user_id
        )
    )
    await db.commit()
    return RedirectResponse(url=f"/subjects/{subject_obj.id}/shares", status_code=303)
