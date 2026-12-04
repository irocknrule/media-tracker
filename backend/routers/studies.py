"""Authenticated, user-owned study tracking and private PDF/image/text storage."""
import io
import logging
import os
import tempfile
import uuid
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError
from sqlalchemy.orm import Session, selectinload

from backend.database import get_db
from backend.models import StudyAttachment, StudySession, StudyTopic, StudyReviewSchedule, User
from backend.routers.auth import get_current_user
from backend.study_schemas import AttachmentResponse, SessionInput, SessionResponse, TopicInput, TopicResponse, ReviewOptionsResponse, TextAnswerInput
from backend.study_scheduler import recalculate_intervals, review_options

router = APIRouter(prefix='/studies', tags=['studies'])
MAX_FILE_BYTES = 20 * 1024 * 1024
UPLOAD_DIR = Path(os.getenv('STUDY_UPLOAD_DIR', 'data/study_uploads'))
logger = logging.getLogger(__name__)


def owned_topic(db, user, topic_id):
    topic = db.query(StudyTopic).filter(StudyTopic.id == topic_id, StudyTopic.user_id == user.id).first()
    if topic is None:
        raise HTTPException(404, 'Study topic not found')
    return topic


def topic_response(topic):
    latest = max(topic.sessions, key=lambda s: (s.studied_on, s.created_at, s.id), default=None)
    return TopicResponse(
        id=topic.id, title=topic.title, subject=topic.subject, source=topic.source,
        notes=topic.notes, archived=topic.archived, initial_review_date=topic.initial_review_date,
        next_review_date=(latest.studied_on + timedelta(days=latest.interval_days)) if latest else topic.initial_review_date,
        last_studied_on=latest.studied_on if latest else None,
        last_result=latest.result if latest else None,
        session_count=len(topic.sessions), total_minutes=sum(s.duration_minutes for s in topic.sessions),
        created_at=topic.created_at,
    )


def owned_session(db, topic, session_id):
    session = db.query(StudySession).filter_by(id=session_id, topic_id=topic.id).first()
    if session is None:
        raise HTTPException(404, 'Study session not found')
    return session


def remove_files(names):
    # Called after committing deletion: a filesystem failure must not roll back the API result.
    for name in names:
        try:
            (UPLOAD_DIR / name).unlink(missing_ok=True)
        except OSError:
            logger.exception('Could not remove study attachment %s', name)


@router.get('/topics', response_model=List[TopicResponse])
def list_topics(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    topics = db.query(StudyTopic).options(selectinload(StudyTopic.sessions).selectinload(StudySession.review_schedule)).filter_by(user_id=user.id).all()
    return sorted((topic_response(t) for t in topics), key=lambda t: (t.archived, t.next_review_date, t.title.lower()))


@router.post('/topics', response_model=TopicResponse, status_code=201)
def create_topic(data: TopicInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    topic = StudyTopic(user_id=user.id, **data.model_dump())
    db.add(topic)
    db.commit()
    db.refresh(topic)
    return topic_response(topic)


@router.get('/topics/{topic_id}', response_model=TopicResponse)
def get_topic(topic_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return topic_response(owned_topic(db, user, topic_id))


@router.put('/topics/{topic_id}', response_model=TopicResponse)
def update_topic(topic_id: int, data: TopicInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    topic = owned_topic(db, user, topic_id)
    for key, value in data.model_dump().items():
        setattr(topic, key, value)
    db.commit()
    db.refresh(topic)
    return topic_response(topic)


@router.delete('/topics/{topic_id}', status_code=204)
def delete_topic(topic_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    topic = owned_topic(db, user, topic_id)
    names = [a.storage_name for a in topic.attachments]
    # Delete session-linked attachments before sessions (also works with FK enforcement).
    for attachment in list(topic.attachments):
        db.delete(attachment)
    db.flush()
    db.expire(topic, ['attachments'])
    db.delete(topic)
    db.commit()
    remove_files(names)


@router.get('/topics/{topic_id}/sessions', response_model=List[SessionResponse])
def list_sessions(topic_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    topic = owned_topic(db, user, topic_id)
    return db.query(StudySession).options(selectinload(StudySession.review_schedule)).filter_by(topic_id=topic.id).order_by(StudySession.studied_on.desc(), StudySession.created_at.desc(), StudySession.id.desc()).all()


@router.get('/topics/{topic_id}/review-options', response_model=ReviewOptionsResponse)
def get_review_options(topic_id: int, studied_on: date = Query(...), exclude_session_id: Optional[int] = None,
                       db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    if not date(1900, 1, 1) <= studied_on <= date(2100, 12, 31):
        raise HTTPException(422, 'Choose a study date between 1900 and 2100')
    topic = owned_topic(db, user, topic_id)
    exclude = owned_session(db, topic, exclude_session_id) if exclude_session_id is not None else None
    return review_options(topic, studied_on, exclude)


def set_session_data(session, data):
    for key, value in data.model_dump(exclude={'scheduling_mode', 'interval_days'}).items():
        setattr(session, key, value)
    if session.review_schedule is None:
        session.review_schedule = StudyReviewSchedule(mode=data.scheduling_mode)
    else:
        session.review_schedule.mode = data.scheduling_mode
    # Automatic values are recalculated on the server using the saved history.
    session.interval_days = data.interval_days if data.scheduling_mode == 'manual' else 1


@router.post('/topics/{topic_id}/sessions', response_model=SessionResponse, status_code=201)
def create_session(topic_id: int, data: SessionInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    topic = owned_topic(db, user, topic_id)
    session = StudySession(topic=topic)
    set_session_data(session, data)
    db.add(session)
    db.flush()
    recalculate_intervals(topic)
    db.commit()
    db.refresh(session)
    return session


@router.put('/topics/{topic_id}/sessions/{session_id}', response_model=SessionResponse)
def update_session(topic_id: int, session_id: int, data: SessionInput, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    topic = owned_topic(db, user, topic_id)
    session = owned_session(db, topic, session_id)
    set_session_data(session, data)
    db.flush()
    recalculate_intervals(topic)
    db.commit()
    db.refresh(session)
    return session


@router.delete('/topics/{topic_id}/sessions/{session_id}', status_code=204)
def delete_session(topic_id: int, session_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    topic = owned_topic(db, user, topic_id)
    session = owned_session(db, topic, session_id)
    attachments = db.query(StudyAttachment).filter_by(session_id=session.id).all()
    names = [a.storage_name for a in attachments]
    for attachment in attachments:
        db.delete(attachment)
    db.flush()
    db.delete(session)
    db.flush()
    db.expire(topic, ['sessions'])
    recalculate_intervals(topic)
    db.commit()
    remove_files(names)


@router.get('/summary')
def summary(today: date = Query(...), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    topics = db.query(StudyTopic).options(selectinload(StudyTopic.sessions).selectinload(StudySession.review_schedule)).filter_by(user_id=user.id).all()
    sessions = [s for topic in topics for s in topic.sessions]
    active = [t for t in topics if not t.archived]
    daily = defaultdict(lambda: {'sessions': 0, 'minutes': 0})
    for s in sessions:
        daily[s.studied_on.isoformat()]['sessions'] += 1
        daily[s.studied_on.isoformat()]['minutes'] += s.duration_minutes
    return {
        'active_topics': len(active),
        'due_topics': sum(topic_response(t).next_review_date <= today for t in active),
        'total_sessions': len(sessions), 'total_minutes': sum(s.duration_minutes for s in sessions),
        'results': dict(Counter(s.result for s in sessions)),
        'daily': [{'date': day, **values} for day, values in sorted(daily.items())],
    }


@router.get('/topics/{topic_id}/attachments', response_model=List[AttachmentResponse])
def list_attachments(topic_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    owned_topic(db, user, topic_id)
    return db.query(StudyAttachment).filter_by(topic_id=topic_id).order_by(StudyAttachment.created_at.desc()).all()


def identify_file(path, filename=''):
    if Path((filename or '').replace('\\', '/')).suffix.lower() == '.txt':
        try:
            text = path.read_bytes().decode('utf-8-sig')
        except UnicodeDecodeError:
            raise HTTPException(415, 'TXT files must be saved as UTF-8 plain text.')
        if any((ord(char) < 32 and char not in '\t\n\r') or 127 <= ord(char) <= 159 for char in text):
            raise HTTPException(415, 'This TXT file contains binary or unsupported control characters.')
        return 'text/plain', '.txt'

    with path.open('rb') as stream:
        header = stream.read(8)
        if header.startswith(b'%PDF-'):
            stream.seek(max(0, path.stat().st_size - 1024))
            if b'%%EOF' not in stream.read():
                raise HTTPException(415, 'This PDF appears incomplete. Upload the original PDF.')
            return 'application/pdf', '.pdf'
    try:
        with Image.open(path) as image:
            fmt = image.format
            image.verify()
        if fmt == 'JPEG':
            return 'image/jpeg', '.jpg'
        if fmt == 'PNG':
            return 'image/png', '.png'
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        pass
    raise HTTPException(415, 'Upload a valid PDF, JPG, PNG, or UTF-8 TXT file.')


@router.post('/topics/{topic_id}/attachments', response_model=AttachmentResponse, status_code=201)
async def upload_attachment(topic_id: int, file: UploadFile = File(...), session_id: Optional[int] = Form(None), db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return await store_attachment(topic_id, file, session_id, db, user)


async def store_attachment(topic_id, file, session_id, db, user, existing=None):
    topic = owned_topic(db, user, topic_id)
    if session_id is not None:
        owned_session(db, topic, session_id)
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    temp_path = None
    final_path = None
    try:
        size = 0
        with tempfile.NamedTemporaryFile(dir=UPLOAD_DIR, delete=False) as stream:
            temp_path = Path(stream.name)
            while chunk := await file.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_FILE_BYTES:
                    raise HTTPException(413, 'File too large. Maximum size is 20 MB.')
                stream.write(chunk)
        if not size:
            raise HTTPException(400, 'The file is empty.')
        content_type, extension = identify_file(temp_path, file.filename)
        storage_name = uuid.uuid4().hex + extension
        final_path = UPLOAD_DIR / storage_name
        temp_path.replace(final_path)
        # The supplied name is display metadata only, never a filesystem path.
        filename = (file.filename or 'notes').replace('\\', '/').rsplit('/', 1)[-1]
        filename = ''.join(c for c in filename if c.isprintable()).strip()[:240] or 'notes' + extension
        old_name = existing.storage_name if existing is not None else None
        if existing is None:
            attachment = StudyAttachment(topic_id=topic.id, session_id=session_id, filename=filename,
                                         storage_name=storage_name, content_type=content_type, size_bytes=size)
            db.add(attachment)
        else:
            attachment = existing
            attachment.storage_name = storage_name
            attachment.content_type = content_type
            attachment.size_bytes = size
        db.flush()
        response = AttachmentResponse.model_validate(attachment)
        db.commit()
        if old_name:
            remove_files([old_name])
        return response
    except Exception:
        db.rollback()
        if final_path:
            final_path.unlink(missing_ok=True)
        raise
    finally:
        if temp_path:
            temp_path.unlink(missing_ok=True)
        await file.close()


def owned_attachment(db, user, attachment_id):
    attachment = db.query(StudyAttachment).join(StudyTopic).filter(
        StudyAttachment.id == attachment_id, StudyTopic.user_id == user.id).first()
    if attachment is None:
        raise HTTPException(404, 'Attachment not found')
    return attachment


@router.put('/attachments/{attachment_id}/text', response_model=AttachmentResponse)
async def update_text_answer(attachment_id: int, data: TextAnswerInput,
                             db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    attachment = owned_attachment(db, user, attachment_id)
    if attachment.content_type != 'text/plain':
        raise HTTPException(415, 'Only TXT answer keys can be edited as text.')
    file = UploadFile(file=io.BytesIO(data.text.encode('utf-8')), filename='answer-key.txt')
    return await store_attachment(attachment.topic_id, file, attachment.session_id, db, user, existing=attachment)


@router.get('/attachments/{attachment_id}/file')
def download_attachment(attachment_id: int, preview: bool = False, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    attachment = owned_attachment(db, user, attachment_id)
    path = UPLOAD_DIR / attachment.storage_name
    if not path.is_file():
        raise HTTPException(404, 'Attachment file is missing. Restore it from backup or upload it again.')
    return FileResponse(path, media_type=attachment.content_type, filename=attachment.filename,
                        content_disposition_type='inline' if preview else 'attachment',
                        headers={'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff'})


@router.delete('/attachments/{attachment_id}', status_code=204)
def delete_attachment(attachment_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    attachment = owned_attachment(db, user, attachment_id)
    name = attachment.storage_name
    db.delete(attachment)
    db.commit()
    remove_files([name])
