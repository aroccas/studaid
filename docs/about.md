# StudAid - Application Overview

## What It Does

StudAid is a web-based flashcard and study review application that helps users learn and retain knowledge through AI-powered question generation and self-testing.

## Tech Stack

| Component | Technology |
|-----------|-------------|
| **Web Framework** | FastAPI (Python) |
| **Server** | Uvicorn |
| **Database** | SQLite with aiosqlite (async) |
| **ORM** | SQLAlchemy 2.0 (async) |
| **Templating** | Jinja2 |
| **Auth** | Session-based auth with passlib/bcrypt |
| **AI/LLM** | OpenAI API (GPT-4o-mini configurable) |
| **Frontend** | Vanilla HTML/CSS (server-rendered) |
| **Containerization** | Docker + Docker Compose |

## Core Features

1. **User Authentication** - Registration with username/password (min 8 chars), login/logout with session management, password hashing with bcrypt

2. **Subject Management** - Create and list subjects (e.g., “Japanese”, “Math”), view subjects with lesson counts, share subjects with other users by username

3. **Lesson Management** - Create lessons within subjects, edit/delete lessons (owner only), view lesson details with content, access control via subject ownership or sharing

4. **AI-Powered Review System** - Generate N questions (1-20) from lesson content using LLM, interactive quiz-taking with lesson content visible, automated grading with explanations, results page showing correct/incorrect with explanations

5. **Review History** - View all completed review sessions, detailed view of past reviews with scores, track progress over time

## Project Structure

```
/app
├── main.py              # FastAPI app entry point, routes setup
├── config.py            # Settings using pydantic-settings
├── database.py         # SQLAlchemy async engine + session
├── models.py           # SQLAlchemy ORM models (User, Subject, Lesson, etc.)
├── schemas.py          # Pydantic schemas for validation
├── llm.py              # LLM integration (generate questions, grade answers)
├── routers/
│   ├── auth.py         # Login, register, logout, session management
│   ├── subjects.py     # CRUD for subjects + sharing
│   ├── lessons.py      # CRUD for lessons
│   └── review.py       # Review session creation, quiz taking, grading
├── utils/
│   └── auth.py         # Password hashing utilities
└── templates/          # Jinja2 HTML templates
    ├── base.html       # Base template with CSS
    ├── index.html      # Dashboard
    ├── auth/           # Login, register, logout pages
    ├── subjects/       # Subject list, view, sharing pages
    ├── lessons/        # Lesson detail, edit, new pages
    ├── review/         # Start review, quiz, results pages
    └── reviews/        # Past review history pages
```

## Data Model

- **User**: id, username, password_hash, created_at
- **Subject**: id, user_id (owner), name, created_at
- **SubjectShare**: id, subject_id, shared_with_user_id, created_at
- **Lesson**: id, user_id, subject_id, title, content, timestamps
- **ReviewSession**: id, user_id, lesson_id, status, question_count, timestamps
- **Question**: id, session_id, question_text, correct_answer
- **Answer**: id, question_id, user_answer, is_correct, llm_explanation

## Notable Aspects

- **Collaborative Learning**: Users can share subjects with others for shared access to lessons
- **Async Throughout**: Uses async/await pattern for database and HTTP operations
- **Docker-Ready**: Ships with Dockerfile and docker-compose.yml for easy deployment
- **Environment Configuration**: Uses .env file for database URL, LLM credentials, and session secret
- **LLM Integration**: Modular design in `llm.py` with separate functions for question generation and answer grading
- **Simple but Functional UI**: Server-side rendered HTML with clean styling