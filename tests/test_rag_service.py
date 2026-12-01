import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services.rag_service import (
    answer_question,
    chunk_transcript_segments,
    generate_notes,
    select_relevant_pdf_pages,
    select_relevant_segments,
)
from app.services.quiz_service import generate_quiz
from app.services.live_transcription import transcribe_live_chunk
from app.services.slide_service import detect_slide_events
from app.services.slide_service import detect_visual_slide_events


def test_select_relevant_segments_ranks_matching_content_and_keeps_timeline_order():
    segments = [
        {"start": 20, "end": 24, "text": "Normalization removes database redundancy."},
        {"start": 5, "end": 9, "text": "A functional dependency links attributes."},
        {"start": 30, "end": 34, "text": "The lecture then discusses indexing."},
    ]

    selected = select_relevant_segments(segments, "Explain functional dependency")

    assert selected == [segments[1]]


def test_detect_slide_events_matches_transcript_to_pdf_and_merges_intervals():
    segments = [
        {"start": 0.0, "end": 4.0, "text": "Normalization removes redundancy"},
        {"start": 4.0, "end": 8.0, "text": "Normalization improves database structure"},
        {"start": 8.0, "end": 12.0, "text": "Indexing improves query performance"},
    ]
    pages = [
        {"page_number": 1, "text": "Normalization redundancy database structure"},
        {"page_number": 2, "text": "Indexes query performance"},
    ]

    detected = detect_slide_events(segments, pages)

    assert detected == [
        {
            "slide_number": 1,
            "start_time": 0.0,
            "end_time": 8.0,
            "confidence": detected[0]["confidence"],
        },
        {
            "slide_number": 2,
            "start_time": 8.0,
            "end_time": 12.0,
            "confidence": detected[1]["confidence"],
        },
    ]


def test_visual_slide_detection_maps_matching_video_frames_to_pdf_page(
    monkeypatch,
    tmp_path,
):
    import fitz
    import app.services.slide_service as slide_service

    pdf_path = tmp_path / "slides.pdf"
    document = fitz.open()
    page = document.new_page(width=64, height=64)
    page.draw_rect(
        fitz.Rect(8, 8, 40, 40),
        color=(0, 0, 0),
        fill=(0, 0, 0),
    )
    document.save(pdf_path)
    rendered = page.get_pixmap(colorspace=fitz.csGRAY, alpha=False)
    frame_bytes = bytes(rendered.samples)
    document.close()

    video_path = tmp_path / "lecture.mp4"
    video_path.write_bytes(b"mock video")
    calls = 0

    def fake_run(command, **kwargs):
        nonlocal calls
        calls += 1
        if "-show_entries" in command:
            return SimpleNamespace(stdout="8.0")
        return SimpleNamespace(stdout=frame_bytes * 4)

    monkeypatch.setattr(slide_service.subprocess, "run", fake_run)
    monkeypatch.setattr(slide_service.settings, "ffmpeg_path", "ffmpeg")

    detected = detect_visual_slide_events(str(video_path), str(pdf_path))

    assert calls == 2
    assert len(detected) == 1
    assert detected[0]["slide_number"] == 1
    assert detected[0]["start_time"] == 0
    assert detected[0]["end_time"] == 8
    assert detected[0]["confidence"] == 1


def test_select_relevant_segments_uses_early_context_when_nothing_matches():
    segments = [
        {"start": 0, "end": 1, "text": "First unrelated excerpt"},
        {"start": 2, "end": 3, "text": "Second unrelated excerpt"},
    ]

    selected = select_relevant_segments(segments, "Explain photosynthesis")

    assert selected == segments


def test_select_relevant_pdf_pages_ranks_matching_pages():
    pages = [
        {"page_number": 1, "text": "Introduction to the lecture."},
        {"page_number": 2, "text": "The second paragraph explains dependencies."},
    ]

    selected = select_relevant_pdf_pages(
        pages,
        "What does the second paragraph explain?",
    )

    assert selected == [pages[1]]


def test_chunk_transcript_segments_preserves_all_text_within_size_limits():
    segments = [
        {"start": index, "end": index + 1, "text": "x" * 6000}
        for index in range(3)
    ]

    chunks = chunk_transcript_segments(segments)

    assert chunks == [[segments[0]], [segments[1]], [segments[2]]]


def test_generate_notes_maps_model_output_to_real_transcript_timestamps(monkeypatch):
    class FakeGroq:
        def __init__(self, api_key):
            assert api_key == "test-key"
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(create=self.create)
            )

        @staticmethod
        def create(**kwargs):
            assert kwargs["response_format"] == {"type": "json_object"}
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content=json.dumps(
                                {"notes": [{"start": 10.2, "text": "Key point"}]}
                            )
                        )
                    )
                ]
            )

    monkeypatch.setattr("app.services.rag_service.settings.groq_api_key", "test-key")
    monkeypatch.setattr("app.services.rag_service.Groq", FakeGroq)

    notes = generate_notes(
        [{"start": 10.0, "end": 14.0, "text": "Lecture content"}]
    )

    assert notes == [{"start": 10.0, "end": 14.0, "text": "Key point"}]


def test_generate_quiz_validates_questions_and_maps_timestamp(monkeypatch):
    class FakeGroq:
        def __init__(self, api_key):
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(create=self.create)
            )

        @staticmethod
        def create(**kwargs):
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content=json.dumps(
                                {
                                    "questions": [
                                        {
                                            "question": "What does a dependency link?",
                                            "options": [
                                                "Attributes",
                                                "Tables",
                                                "Indexes",
                                                "Rows",
                                            ],
                                            "answer_index": 0,
                                            "explanation": "It links attributes.",
                                            "start": 10.2,
                                        }
                                    ]
                                }
                            )
                        )
                    )
                ]
            )

    monkeypatch.setattr("app.services.quiz_service.settings.groq_api_key", "test-key")
    monkeypatch.setattr("app.services.quiz_service.Groq", FakeGroq)

    questions = generate_quiz(
        [{"start": 10.0, "end": 14.0, "text": "Lecture content"}]
    )

    assert questions[0]["start"] == 10.0
    assert questions[0]["answer_index"] == 0


def test_answer_question_includes_mapped_slide_text(monkeypatch):
    class FakeGroq:
        def __init__(self, api_key):
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(create=self.create)
            )

        @staticmethod
        def create(**kwargs):
            messages = kwargs["messages"]
            assert "Functional dependency" in messages[1]["content"]
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content=json.dumps(
                                {
                                    "heading": "Functional dependency",
                                    "main_point": "It links attributes.",
                                    "key_points": [
                                        "One attribute determines another."
                                    ],
                                }
                            )
                        )
                    )
                ]
            )

    monkeypatch.setattr("app.services.rag_service.settings.groq_api_key", "test-key")
    monkeypatch.setattr("app.services.rag_service.Groq", FakeGroq)

    result = answer_question(
        [{"start": 10, "end": 12, "text": "Attributes determine other values."}],
        "What is shown?",
        slide_text="Functional dependency: A determines B.",
    )

    assert result["answer"] == "It links attributes."
    assert result["heading"] == "Functional dependency"
    assert result["key_points"] == ["One attribute determines another."]


def test_answer_question_uses_pdf_pages_without_transcript(monkeypatch):
    class FakeGroq:
        def __init__(self, api_key):
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(create=self.create)
            )

        @staticmethod
        def create(**kwargs):
            assert "[PDF page 1]" in kwargs["messages"][1]["content"]
            assert kwargs["response_format"] == {"type": "json_object"}
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content=json.dumps(
                                {
                                    "heading": "Functional dependencies",
                                    "main_point": (
                                        "It explains functional dependencies."
                                    ),
                                    "key_points": [],
                                }
                            )
                        )
                    )
                ]
            )

    monkeypatch.setattr("app.services.rag_service.settings.groq_api_key", "test-key")
    monkeypatch.setattr("app.services.rag_service.Groq", FakeGroq)

    result = answer_question(
        [],
        "What does the second paragraph explain?",
        pdf_pages=[
            {
                "page_number": 1,
                "text": "The second paragraph explains functional dependencies.",
            }
        ],
    )

    assert result["answer"] == "It explains functional dependencies."
    assert result["sources"] == []
    assert result["pdf_sources"][0]["page_number"] == 1


def test_answer_question_rejects_unstructured_provider_output(monkeypatch):
    class FakeGroq:
        def __init__(self, api_key):
            self.chat = SimpleNamespace(
                completions=SimpleNamespace(
                    create=lambda **kwargs: SimpleNamespace(
                        choices=[
                            SimpleNamespace(
                                message=SimpleNamespace(content="Unstructured answer")
                            )
                        ]
                    )
                )
            )

    monkeypatch.setattr("app.services.rag_service.settings.groq_api_key", "test-key")
    monkeypatch.setattr("app.services.rag_service.Groq", FakeGroq)

    with pytest.raises(RuntimeError, match="invalid answer"):
        answer_question(
            [{"start": 0, "end": 1, "text": "Lecture content"}],
            "What is the key idea?",
        )


def test_live_transcription_converts_supported_audio_and_trims_text(monkeypatch, tmp_path):
    captured = {}

    def fake_extract_audio(source_path):
        source = Path(source_path)
        captured["source_suffix"] = source.suffix
        captured["source_bytes"] = source.read_bytes()
        return str(tmp_path / "chunk.wav")

    monkeypatch.setattr(
        "app.services.live_transcription.extract_audio",
        fake_extract_audio,
    )
    monkeypatch.setattr(
        "app.services.live_transcription.transcribe_audio",
        lambda audio_path: SimpleNamespace(text="  Hello there  "),
    )

    text = transcribe_live_chunk(b"audio bytes", "audio/webm;codecs=opus")

    assert text == "Hello there"
    assert captured == {
        "source_suffix": ".webm",
        "source_bytes": b"audio bytes",
    }


def test_live_transcription_rejects_unsupported_audio_format():
    with pytest.raises(ValueError, match="Unsupported"):
        transcribe_live_chunk(b"audio bytes", "audio/unsupported")
