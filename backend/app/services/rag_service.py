import json
import re
from typing import Any

from groq import Groq

from app.config import settings

STOP_WORDS = {
    "about", "after", "again", "also", "and", "are", "because", "been",
    "before", "being", "but", "can", "could", "did", "does", "during",
    "for", "from", "have", "into", "its", "lecture", "may", "might",
    "more", "most", "not", "our", "please", "should", "that", "their",
    "the", "them", "then", "there", "these", "they", "this", "those", "through",
    "what", "when", "where", "which", "while", "with", "would", "your",
}


def _tokens(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-z0-9]{3,}", text.lower())
        if token not in STOP_WORDS
    }


def select_relevant_segments(
    segments: list[dict[str, Any]],
    question: str,
    limit: int = 10,
) -> list[dict[str, Any]]:
    question_tokens = _tokens(question)
    candidates = [
        (index, segment, len(question_tokens & _tokens(str(segment.get("text", "")))))
        for index, segment in enumerate(segments)
        if str(segment.get("text", "")).strip()
    ]
    if not candidates:
        return []

    ranked = sorted(
        (candidate for candidate in candidates if candidate[2] > 0),
        key=lambda item: (-item[2], item[0]),
    )
    selected = ranked[:limit] if ranked else candidates[:limit]
    return [segment for _, segment, _ in sorted(selected, key=lambda item: item[0])]


def select_relevant_pdf_pages(
    pages: list[dict[str, Any]],
    question: str,
    limit: int = 4,
) -> list[dict[str, Any]]:
    question_tokens = _tokens(question)
    candidates = [
        (
            index,
            page,
            len(question_tokens & _tokens(str(page.get("text", "")))),
        )
        for index, page in enumerate(pages)
        if str(page.get("text", "")).strip()
    ]
    if not candidates:
        return []

    ranked = sorted(
        (candidate for candidate in candidates if candidate[2] > 0),
        key=lambda item: (-item[2], item[0]),
    )
    selected = ranked[:limit] if ranked else candidates[:limit]
    return [
        {
            "page_number": int(page.get("page_number", index + 1)),
            "text": str(page.get("text", "")).strip(),
        }
        for index, page, _ in sorted(selected, key=lambda item: item[0])
    ]


def answer_question(
    segments: list[dict[str, Any]],
    question: str,
    slide_text: str = "",
    pdf_pages: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if not settings.groq_api_key:
        raise ValueError("GROQ_API_KEY is not configured")

    relevant_segments = select_relevant_segments(segments, question)
    relevant_pdf_pages = select_relevant_pdf_pages(pdf_pages or [], question)

    sources = []
    context_lines = []
    for segment in relevant_segments:
        text = str(segment["text"]).strip()
        try:
            start = float(segment.get("start", 0))
            end = float(segment.get("end", start))
        except (TypeError, ValueError):
            continue
        sources.append({"start": start, "end": end, "text": text})
        context_lines.append(f"[{start:.2f}s - {end:.2f}s] {text}")

    if not sources and not relevant_pdf_pages and not slide_text.strip():
        raise ValueError("No transcript or extractable PDF text is available")

    transcript_context = "\n".join(context_lines)
    slide_context = slide_text.strip()[:10000]
    pdf_context = "\n\n".join(
        f"[PDF page {page['page_number']}]\n{page['text'][:4000]}"
        for page in relevant_pdf_pages
    )
    context_sections = []
    if transcript_context:
        context_sections.append(f"Transcript excerpts:\n{transcript_context}")
    if pdf_context:
        context_sections.append(f"PDF excerpts:\n{pdf_context}")
    if slide_context:
        context_sections.append(f"Current slide text:\n{slide_context}")
    context_sections.append(f"Question: {question}")
    user_context = "\n\n".join(context_sections)
    response = Groq(api_key=settings.groq_api_key).chat.completions.create(
        model=settings.groq_chat_model,
        messages=[
            {
                "role": "system",
                "content": (
                    "Answer using only the supplied lecture transcript, PDF "
                    "pages, and slide text. If they do not contain enough "
                    "information, say so clearly. Do not invent facts, "
                    "timestamps, or PDF page numbers. Return a JSON object "
                    "with exactly these fields: 'heading' (a concise topic "
                    "heading, using a source heading when available), "
                    "'main_point' (a direct answer in one or two sentences), "
                    "and 'key_points' (an array of up to four distinct "
                    "supporting points). Keep the heading separate from the "
                    "explanation. If the material does not answer the "
                    "question, say that in 'main_point' and return an empty "
                    "'key_points' array."
                ),
            },
            {
                "role": "user",
                "content": user_context,
            },
        ],
        response_format={"type": "json_object"},
        temperature=0.1,
        max_tokens=700,
    )
    content = response.choices[0].message.content
    if not content:
        raise RuntimeError("The AI provider returned an empty answer")

    try:
        structured_answer = json.loads(content)
    except json.JSONDecodeError as exc:
        raise RuntimeError("The AI provider returned an invalid answer") from exc

    heading = (
        structured_answer.get("heading")
        if isinstance(structured_answer, dict)
        else None
    )
    main_point = (
        structured_answer.get("main_point")
        if isinstance(structured_answer, dict)
        else None
    )
    key_points = (
        structured_answer.get("key_points")
        if isinstance(structured_answer, dict)
        else None
    )
    if (
        not isinstance(heading, str)
        or not heading.strip()
        or not isinstance(main_point, str)
        or not main_point.strip()
        or not isinstance(key_points, list)
        or len(key_points) > 4
        or any(not isinstance(point, str) or not point.strip() for point in key_points)
    ):
        raise RuntimeError("The AI provider returned an invalid structured answer")

    heading = heading.strip()
    main_point = main_point.strip()
    key_points = [point.strip() for point in key_points]
    return {
        "answer": main_point,
        "heading": heading,
        "main_point": main_point,
        "key_points": key_points,
        "sources": sources,
        "pdf_sources": [
            {"page_number": page["page_number"], "text": page["text"][:500]}
            for page in relevant_pdf_pages
        ],
    }


def chunk_transcript_segments(
    segments: list[dict[str, Any]],
    max_characters: int = 10000,
    max_segments: int = 60,
) -> list[list[dict[str, Any]]]:
    chunks: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    current_characters = 0

    for segment in segments:
        text = str(segment.get("text", "")).strip()
        if not text:
            continue
        if current and (
            current_characters + len(text) > max_characters
            or len(current) >= max_segments
        ):
            chunks.append(current)
            current = []
            current_characters = 0
        current.append(segment)
        current_characters += len(text)

    if current:
        chunks.append(current)
    return chunks


def generate_notes(segments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if not settings.groq_api_key:
        raise ValueError("GROQ_API_KEY is not configured")

    chunks = chunk_transcript_segments(segments)
    if not chunks:
        raise ValueError("No transcript segments are available")

    client = Groq(api_key=settings.groq_api_key)
    notes: list[dict[str, Any]] = []
    for chunk in chunks:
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
                        "Create concise study notes using only the lecture "
                        "transcript. Return a JSON object with a 'notes' array. "
                        "Each array item must have 'start' (a numeric timestamp "
                        "copied exactly from an excerpt) and 'text' (one useful "
                        "note). Use at most 5 notes. Do not invent facts or "
                        "timestamps."
                    ),
                },
                {
                    "role": "user",
                    "content": "Transcript excerpts:\n" + "\n".join(context_lines),
                },
            ],
            response_format={"type": "json_object"},
            temperature=0.1,
            max_tokens=700,
        )
        content = response.choices[0].message.content
        if not content:
            raise RuntimeError("The AI provider returned empty notes")
        try:
            result = json.loads(content)
        except json.JSONDecodeError as exc:
            raise RuntimeError("The AI provider returned invalid note data") from exc

        generated_notes = result.get("notes") if isinstance(result, dict) else None
        if not isinstance(generated_notes, list):
            raise RuntimeError("The AI provider returned invalid note data")

        for item in generated_notes:
            if (
                not isinstance(item, dict)
                or not isinstance(item.get("text"), str)
                or not item["text"].strip()
            ):
                raise RuntimeError("The AI provider returned invalid note data")
            try:
                requested_start = float(item["start"])
            except (KeyError, TypeError, ValueError) as exc:
                raise RuntimeError("The AI provider returned invalid note timestamps") from exc
            source = min(
                chunk,
                key=lambda segment: abs(
                    float(segment.get("start", 0)) - requested_start
                ),
            )
            start = float(source.get("start", 0))
            end = float(source.get("end", start))
            notes.append(
                {"start": start, "end": end, "text": item["text"].strip()}
            )

    if not notes:
        raise RuntimeError("The AI provider did not generate any notes")
    return sorted(notes, key=lambda note: note["start"])
