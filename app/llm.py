import httpx
import json
from app.config import get_settings

settings = get_settings()


async def generate_questions(
    lesson_content: str,
    count: int,
    recent_questions: list[str] | None = None,
    failed_qa_pairs: list[dict] | None = None,
    custom_instructions: str | None = None,
) -> list[dict]:
    context_sections = ""

    if custom_instructions:
        context_sections += "CUSTOM REVIEWER INSTRUCTIONS:\n"
        context_sections += f"{custom_instructions}\n\n"

    if recent_questions:
        context_sections += "AVOID THESE RECENT QUESTIONS (generate different ones covering the same concepts but with different wording or focus):\n"
        for i, q in enumerate(recent_questions, 1):
            context_sections += f"{i}. {q}\n"
        context_sections += "\n"

    if failed_qa_pairs:
        context_sections += "FOCUS ON THESE WEAK POINTS (common errors or misunderstandings students have with this material):\n"
        for i, pair in enumerate(failed_qa_pairs, 1):
            context_sections += f"{i}. Q: {pair['question']}\n   A: {pair['answer']}\n"
        context_sections += "\n"

    prompt = f"""You are a helpful teaching assistant. Based on the following lesson content, generate {count} questions to test the learner's understanding.

Return ONLY valid JSON in this exact format:
{{"questions": [{{"question": "...", "correct_answer": "..."}}]}}

Each question should test understanding of key concepts from the lesson. Make questions clear and specific. The correct_answer should be a complete, correct response.

{context_sections if context_sections else ""}LESSON CONTENT:
{lesson_content}

Return ONLY the JSON, no additional text."""

    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            f"{settings.llm_base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.llm_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.llm_model,
                "messages": [
                    {"role": "system", "content": "You are a helpful teaching assistant that generates quiz questions."},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.7,
            },
        )
        response.raise_for_status()
        data = response.json()
        content = data["choices"][0]["message"]["content"]
        parsed = json.loads(content.strip())
        return parsed["questions"]


async def grade_answer(question: str, correct_answer: str, user_answer: str) -> dict:
    prompt = f"""You are grading a learner's answer to a question.

QUESTION: {question}
CORRECT ANSWER: {correct_answer}
LEARNER'S ANSWER: {user_answer}

Evaluate whether the learner's answer is correct or incorrect. Be fair and generous - if the meaning is correct even if worded differently, consider it correct.

Return ONLY valid JSON in this format:
{{"correct": true or false, "explanation": "Brief explanation of why it's correct or incorrect, and what the learner should know."}}"""

    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            f"{settings.llm_base_url}/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.llm_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.llm_model,
                "messages": [
                    {"role": "system", "content": "You are a fair and helpful grading assistant."},
                    {"role": "user", "content": prompt},
                ],
                "temperature": 0.3,
            },
        )
        response.raise_for_status()
        data = response.json()
        content = data["choices"][0]["message"]["content"]
        return json.loads(content.strip())
