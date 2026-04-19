from fastapi import APIRouter, Depends, HTTPException, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, or_
from sqlalchemy.orm import selectinload
from app.database import get_db
from app.models import Lesson, ReviewSession, Question, Answer, User, Subject, SubjectShare
from app.routers.auth import get_current_user
from app.llm import generate_questions, grade_answer
from datetime import datetime
import json
from app.config import get_settings

settings = get_settings()
from jinja2 import Environment, FileSystemLoader
jinja_env = Environment(loader=FileSystemLoader("app/templates"))


def render_template(template_name: str, context: dict) -> str:
    template = jinja_env.get_template(template_name)
    return template.render(context, config=settings)


async def get_review_context(db: AsyncSession, user_id: int, lesson_id: int) -> tuple[list[str], list[dict]]:
    recent_questions: list[str] = []
    failed_qa_pairs: list[dict] = []

    recent_result = await db.execute(
        select(Question.question_text)
        .join(ReviewSession, Question.session_id == ReviewSession.id)
        .where(
            ReviewSession.user_id == user_id,
            ReviewSession.lesson_id == lesson_id,
            ReviewSession.status == "completed",
        )
        .order_by(ReviewSession.completed_at.desc())
        .limit(settings.review_recent_questions_count)
    )
    recent_questions = [row[0] for row in recent_result.fetchall()]

    failed_result = await db.execute(
        select(Question.question_text, Question.correct_answer)
        .join(ReviewSession, Question.session_id == ReviewSession.id)
        .join(Answer, Answer.question_id == Question.id)
        .where(
            ReviewSession.user_id == user_id,
            ReviewSession.lesson_id == lesson_id,
            ReviewSession.status == "completed",
            Answer.is_correct == False,
        )
        .order_by(ReviewSession.completed_at.desc())
        .limit(settings.review_failed_qa_count)
    )
    failed_qa_pairs = [
        {"question": row[0], "answer": row[1]}
        for row in failed_result.fetchall()
    ]

    return recent_questions, failed_qa_pairs


router = APIRouter()


@router.get("/lessons/{lesson_id}/review", response_class=HTMLResponse)
async def start_review_form(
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
    )
    lesson = result.scalar_one_or_none()
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found")
    return render_template("review/start.html", {"lesson": lesson, "user": user})


@router.post("/lessons/{lesson_id}/review")
async def start_review(
    request: Request,
    lesson_id: int,
    question_count: int = Form(default=5, ge=1, le=20),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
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
    )
    lesson = result.scalar_one_or_none()
    if not lesson:
        raise HTTPException(status_code=404, detail="Lesson not found")

    session = ReviewSession(user_id=user.id, lesson_id=lesson.id, question_count=question_count, status="in_progress")
    db.add(session)
    await db.commit()
    await db.refresh(session)

    recent_questions, failed_qa_pairs = await get_review_context(db, user.id, lesson.id)

    try:
        questions_data = await generate_questions(
            lesson.content,
            question_count,
            recent_questions=recent_questions if recent_questions else None,
            failed_qa_pairs=failed_qa_pairs if failed_qa_pairs else None,
            custom_instructions=lesson.review_points if lesson.review_points else None,
        )
    except Exception as e:
        session.status = "failed"
        await db.commit()
        raise HTTPException(status_code=500, detail=f"Failed to generate questions: {str(e)}")

    for q in questions_data:
        question = Question(session_id=session.id, question_text=q["question"], correct_answer=q["correct_answer"])
        db.add(question)
    await db.commit()

    return RedirectResponse(url=f"/review/{session.id}", status_code=303)


@router.get("/reviews", response_class=HTMLResponse)
async def list_reviews(
    request: Request,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if user.is_admin:
        return RedirectResponse(url="/admin", status_code=303)
    result = await db.execute(
        select(ReviewSession)
        .where(ReviewSession.user_id == user.id, ReviewSession.status == "completed")
        .options(selectinload(ReviewSession.lesson), selectinload(ReviewSession.questions).selectinload(Question.answers))
        .order_by(ReviewSession.completed_at.desc())
    )
    sessions = result.scalars().all()

    reviews_data = []
    for session in sessions:
        correct_count = sum(1 for q in session.questions for a in q.answers if a.is_correct)
        total_count = len(session.questions)
        reviews_data.append({
            "id": session.id,
            "lesson_title": session.lesson.title,
            "lesson_id": session.lesson.id,
            "completed_at": session.completed_at,
            "correct_count": correct_count,
            "total_count": total_count,
            "question_count": session.question_count,
        })

    accessible_subquery = select(Subject.id).where(
        or_(
            Subject.user_id == user.id,
            Subject.id.in_(select(SubjectShare.subject_id).where(SubjectShare.shared_with_user_id == user.id))
        )
    )

    reviewed_subquery = select(ReviewSession.lesson_id).where(
        ReviewSession.user_id == user.id,
        ReviewSession.status == "completed"
    )

    unreviewed_result = await db.execute(
        select(Lesson, Subject.name)
        .join(Subject, Lesson.subject_id == Subject.id)
        .where(
            Lesson.subject_id.in_(accessible_subquery),
            ~Lesson.id.in_(reviewed_subquery)
        )
        .order_by(Lesson.updated_at.desc())
    )
    unreviewed_data = [
        {"lesson_id": row[0].id, "lesson_title": row[0].title, "subject_name": row[1]}
        for row in unreviewed_result.all()
    ]

    return render_template("reviews/index.html", {
        "reviews": reviews_data,
        "unreviewed_lessons": unreviewed_data,
        "user": user,
    })


@router.get("/reviews/{session_id}", response_class=HTMLResponse)
async def get_past_review(
    request: Request,
    session_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if user.is_admin:
        return RedirectResponse(url="/admin", status_code=303)
    result = await db.execute(
        select(ReviewSession)
        .where(ReviewSession.id == session_id, ReviewSession.user_id == user.id)
        .options(selectinload(ReviewSession.lesson), selectinload(ReviewSession.questions).selectinload(Question.answers))
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    correct_count = sum(1 for q in session.questions for a in q.answers if a.is_correct)
    total_count = len(session.questions)

    return render_template("reviews/detail.html", {
        "review_session": session,
        "lesson": session.lesson,
        "questions": session.questions,
        "correct_count": correct_count,
        "total_count": total_count,
        "user": user,
    })


@router.get("/review/{session_id}", response_class=HTMLResponse)
async def get_review_session(
    request: Request,
    session_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if user.is_admin:
        return RedirectResponse(url="/admin", status_code=303)
    result = await db.execute(
        select(ReviewSession)
        .where(ReviewSession.id == session_id, ReviewSession.user_id == user.id)
        .options(selectinload(ReviewSession.lesson), selectinload(ReviewSession.questions))
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    if session.status == "completed":
        return RedirectResponse(url=f"/reviews/{session_id}", status_code=303)

    answers_result = await db.execute(
        select(Answer).where(Answer.question_id.in_([q.id for q in session.questions]))
    )
    answers = {a.question_id: a for a in answers_result.scalars().all()}

    return render_template("review/review.html", {
        "review_session": session,
        "lesson": session.lesson,
        "questions": session.questions,
        "answers": answers,
        "user": user,
    })


@router.post("/review/{session_id}")
async def submit_review(
    request: Request,
    session_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if user.is_admin:
        return RedirectResponse(url="/admin", status_code=303)
    result = await db.execute(
        select(ReviewSession)
        .where(ReviewSession.id == session_id, ReviewSession.user_id == user.id)
        .options(selectinload(ReviewSession.questions))
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    if session.status == "completed":
        return RedirectResponse(url=f"/review/{session_id}", status_code=303)

    form_data = await request.form()
    answers_raw = form_data.get("answers_json")
    if not answers_raw:
        raise HTTPException(status_code=400, detail="No answers submitted")
    answers_data = json.loads(answers_raw)

    for question in session.questions:
        user_answer_text = answers_data.get(str(question.id), "")
        if not user_answer_text:
            continue

        grading = await grade_answer(question.question_text, question.correct_answer, user_answer_text)

        answer = Answer(
            question_id=question.id,
            user_answer=user_answer_text,
            is_correct=grading["correct"],
            llm_explanation=grading["explanation"],
        )
        db.add(answer)

    session.status = "completed"
    session.completed_at = datetime.utcnow()
    await db.commit()

    return RedirectResponse(url=f"/review/{session_id}/results", status_code=303)


@router.get("/review/{session_id}/results", response_class=HTMLResponse)
async def get_review_results(
    request: Request,
    session_id: int,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if user.is_admin:
        return RedirectResponse(url="/admin", status_code=303)
    result = await db.execute(
        select(ReviewSession)
        .where(ReviewSession.id == session_id, ReviewSession.user_id == user.id)
        .options(selectinload(ReviewSession.lesson), selectinload(ReviewSession.questions).selectinload(Question.answers))
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    correct_count = sum(1 for q in session.questions for a in q.answers if a.is_correct)
    total_count = len(session.questions)

    return render_template("review/results.html", {
        "review_session": session,
        "lesson": session.lesson,
        "questions": session.questions,
        "correct_count": correct_count,
        "total_count": total_count,
        "user": user,
    })
