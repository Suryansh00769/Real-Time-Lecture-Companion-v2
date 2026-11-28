def find_slide_for_timestamp(slide_events: list[dict], timestamp: float) -> dict | None:
    for event in slide_events:
        if event["start_time"] <= timestamp:
            end = event.get("end_time")
            if end is None or timestamp <= end:
                return event
    return None
