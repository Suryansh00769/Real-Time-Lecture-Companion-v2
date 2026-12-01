import json
from typing import Any

from groq import Groq

from app.config import settings
from app.services.rag_service import chunk_transcript_segments

MAX_QUESTIONS = 10


def generate_quiz(segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not settings.groq_api_key:
        raise ValueError("GROQ_API_KEY is not configured")

    chunks = chunk_transcript_segments(segments)
    if not chunks:
        raise ValueError("No transcript segments are available")

    client = Groq(api_key=settings.groq_api_key)
    questions: list[dict[str, Any]] = []
    for chunk in chunks:
        remaining = MAX_QUESTIONS - len(questions)
        if remaining <= 0:
            break
        context_lines = [
            f"[{float(segment.get('start', 0)):.2f}s] "
            f"{str(segment.get('text', '')).strip()}"
            for segment in chunk
        ]
        response = client.chat.completions.create(
            model=settings.groq_chat_model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Create up to 5 useful multiple-choice study questions "
                        "using only the lecture transcript. Return a JSON object "
                        "with a 'questions' array. Every item must contain "
                        "'question', 'options' (exactly 4 distinct strings), "
                        "'answer_index' (integer from 0 to 3), 'explanation', "
                        "and 'start' (a numeric timestamp copied exactly from "
                        "one excerpt). Include exactly one correct option. Do "
                        "not invent facts or timestamps."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        f"Create no more than {min(5, remaining)} questions.\n"
                        "Transcript excerpts:\n" + "\n".join(context_lines)
                    ),
                },
            ],
            response_format={"type": "json_object"},
            temperature=0.1,
            max_tokens=1600,
        )
        content = response.choices[0].message.content
        if not content:
            raise RuntimeError("The AI provider returned an empty quiz")
        try:
            result = json.loads(content)
        except json.JSONDecodeError as exc:
            raise RuntimeError("The AI provider returned invalid quiz data") from exc

        generated_questions = (
            result.get("questions") if isinstance(result, dict) else None
        )
        if not isinstance(generated_questions, list):
            raise RuntimeError("The AI provider returned invalid quiz data")

        for item in generated_questions:
            if not isinstance(item, dict):
                raise RuntimeError("The AI provider returned invalid quiz data")
            question = item.get("question")
            options = item.get("options")
            explanation = item.get("explanation")
            answer_index = item.get("answer_index")
            if (
                not isinstance(question, str)
                or not question.strip()
                or not isinstance(options, list)
                or len(options) != 4
                or any(not isinstance(option, str) or not option.strip() for option in options)
                or len({option.strip().casefold() for option in options}) != 4
                or not isinstance(explanation, str)
                or not explanation.strip()
                or isinstance(answer_index, bool)
                or not isinstance(answer_index, int)
                or not 0 <= answer_index < 4
            ):
                raise RuntimeError("The AI provider returned invalid quiz questions")
            try:
                requested_start = float(item["start"])
            except (KeyError, TypeError, ValueError) as exc:
                raise RuntimeError("The AI provider returned invalid quiz timestamps") from exc

            source = min(
                chunk,
                key=lambda segment: abs(
                    float(segment.get("start", 0)) - requested_start
                ),
            )
            start = float(source.get("start", 0))
            end = float(source.get("end", start))
            questions.append(
                {
                    "question": question.strip(),
                    "options": [option.strip() for option in options],
                    "answer_index": answer_index,
                    "explanation": explanation.strip(),
                    "start": start,
                    "end": end,
                }
            )
            if len(questions) >= MAX_QUESTIONS:
                break

    if not questions:
        raise RuntimeError("The AI provider did not generate any quiz questions")
    return sorted(questions, key=lambda question: question["start"])
