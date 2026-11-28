def build_lecture_context(transcript: str, slide_text: str, question: str) -> str:
    return f'''
Question:
{question}

Relevant transcript:
{transcript}

Relevant slide:
{slide_text}
'''.strip()

def answer_question(context: str) -> str:
    # Placeholder for LLM integration.
    return "LLM integration is not configured yet."
