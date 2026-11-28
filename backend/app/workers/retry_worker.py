def retry_failed_job(job_id: int) -> None:
    # Planned: persist failed chunk, retry with backoff, then mark
    # completed or permanently_failed.
    pass
