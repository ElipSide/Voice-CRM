from pathlib import Path
import httpx
from sqlalchemy.orm import Session
from config import settings
from db.models import CallAttempt


def download_recording_to_local(db: Session, attempt_id: int, recording_url: str) -> str | None:
    if not settings.STORE_RECORDINGS_LOCALLY:
        return None
    attempt = db.query(CallAttempt).filter(CallAttempt.id == attempt_id).first()
    if not attempt:
        return None
    target_dir = Path(settings.RECORDINGS_DIR)
    target_dir.mkdir(parents=True, exist_ok=True)
    filename = f"attempt_{attempt_id}.mp3"
    target = target_dir / filename
    with httpx.Client(timeout=60) as client:
        response = client.get(recording_url)
        response.raise_for_status()
        target.write_bytes(response.content)
    attempt.recording_storage_key = str(target)
    db.commit()
    return str(target)
