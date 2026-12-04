"""Run with python -m unittest discover -s tests -v. No live database or server needed."""
import asyncio
import io
import json
import os
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlencode
from unittest.mock import patch

# Importing the app's database module must never point at personal data in tests.
os.environ['DATABASE_URL'] = 'sqlite:///:memory:'
from fastapi import FastAPI
from PIL import Image
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from backend.database import get_db
from backend.models import Base, User, StudyAttachment
from backend.routers import studies
from backend.routers.auth import create_access_token


class StudiesTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
        @event.listens_for(self.engine, 'connect')
        def enforce_foreign_keys(connection, record):
            connection.execute('PRAGMA foreign_keys=ON')
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        with self.Session() as db:
            db.add_all([User(username='alice', password_hash='unused'), User(username='bob', password_hash='unused')])
            db.commit()
        self.app = FastAPI()
        self.app.include_router(studies.router)
        def test_db():
            with self.Session() as db:
                yield db
        self.app.dependency_overrides[get_db] = test_db
        self.temp = tempfile.TemporaryDirectory()
        self.patch = patch.object(studies, 'UPLOAD_DIR', Path(self.temp.name))
        self.patch.start()

    def tearDown(self):
        self.patch.stop()
        self.temp.cleanup()
        self.engine.dispose()

    async def request(self, method, path, data=None, user='alice', raw=None, content_type=None, query=None):
        body = raw if raw is not None else json.dumps(data).encode() if data is not None else b''
        headers = [(b'host', b'testserver'), (b'content-length', str(len(body)).encode())]
        if user:
            headers.append((b'authorization', ('Bearer ' + create_access_token({'sub': user})).encode()))
        if content_type or data is not None:
            headers.append((b'content-type', (content_type or 'application/json').encode()))
        scope = {'type': 'http', 'asgi': {'version': '3.0', 'spec_version': '2.4'}, 'http_version': '1.1',
                 'method': method, 'scheme': 'http', 'path': path, 'raw_path': path.encode(),
                 'query_string': urlencode(query or {}).encode(), 'root_path': '', 'headers': headers,
                 'client': ('127.0.0.1', 1), 'server': ('testserver', 80)}
        sent = False
        async def receive():
            nonlocal sent
            if not sent:
                sent = True
                return {'type': 'http.request', 'body': body, 'more_body': False}
            await asyncio.sleep(3600)
        messages = []
        async def send(message):
            messages.append(message)
        await self.app(scope, receive, send)
        start = next(m for m in messages if m['type'] == 'http.response.start')
        result = b''.join(m.get('body', b'') for m in messages if m['type'] == 'http.response.body')
        response_headers = dict(start['headers'])
        if result and b'application/json' in response_headers.get(b'content-type', b''):
            result = json.loads(result)
        return start['status'], result, response_headers

    async def topic(self, title='Cellular respiration', user='alice'):
        status, data, _ = await self.request('POST', '/studies/topics', {
            'title': title, 'subject': 'Biology', 'notes': 'Chapter 4',
            'initial_review_date': '2026-12-01'}, user=user)
        self.assertEqual(status, 201, data)
        return data

    async def session(self, topic_id, date='2026-12-03', days=7):
        status, data, _ = await self.request('POST', f'/studies/topics/{topic_id}/sessions', {
            'studied_on': date, 'duration_minutes': 25, 'result': 'good', 'interval_days': days,
            'knowledge_gaps': 'Electron transport chain'})
        self.assertEqual(status, 201, data)
        return data

    async def upload(self, topic_id, payload, filename='notes.pdf', session_id=None, user='alice'):
        boundary = 'study-test-boundary'
        body = b''
        if session_id is not None:
            body += f'--{boundary}\r\nContent-Disposition: form-data; name="session_id"\r\n\r\n{session_id}\r\n'.encode()
        body += f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\nContent-Type: application/octet-stream\r\n\r\n'.encode()
        body += payload + f'\r\n--{boundary}--\r\n'.encode()
        return await self.request('POST', f'/studies/topics/{topic_id}/attachments', raw=body,
                                  content_type=f'multipart/form-data; boundary={boundary}', user=user)

    async def test_topics_scheduling_and_history_edits(self):
        topic = await self.topic()
        older = await self.session(topic['id'], '2026-12-01', 2)
        latest = await self.session(topic['id'])
        # A backdated entry must not overwrite the latest session's schedule.
        await self.session(topic['id'], '2026-11-01', 30)
        status, current, _ = await self.request('GET', f"/studies/topics/{topic['id']}")
        self.assertEqual(current['next_review_date'], '2026-12-10')
        self.assertEqual(current['session_count'], 3)
        status, _, _ = await self.request('PUT', f"/studies/topics/{topic['id']}/sessions/{latest['id']}", {
            'studied_on': '2026-12-03', 'duration_minutes': 30, 'result': 'hard', 'interval_days': 3})
        self.assertEqual(status, 200)
        _, current, _ = await self.request('GET', f"/studies/topics/{topic['id']}")
        self.assertEqual(current['next_review_date'], '2026-12-06')
        self.assertEqual((await self.request('DELETE', f"/studies/topics/{topic['id']}/sessions/{latest['id']}"))[0], 204)
        _, current, _ = await self.request('GET', f"/studies/topics/{topic['id']}")
        self.assertEqual(current['next_review_date'], '2026-12-03')
        self.assertEqual(current['last_studied_on'], older['studied_on'])

    async def test_authentication_and_owner_isolation(self):
        topic = await self.topic()
        self.assertEqual((await self.request('GET', '/studies/topics', user=None))[0], 401)
        self.assertEqual((await self.request('GET', '/studies/topics', user='bob'))[1], [])
        for method, suffix, data in [('GET', '', None), ('DELETE', '', None), ('GET', '/sessions', None),
                                     ('GET', '/attachments', None), ('POST', '/sessions', {
                                         'studied_on': '2026-12-03', 'duration_minutes': 10, 'result': 'easy', 'interval_days': 14})]:
            self.assertEqual((await self.request(method, f"/studies/topics/{topic['id']}{suffix}", data, user='bob'))[0], 404)
        status, file, _ = await self.upload(topic['id'], b'%PDF-1.4\nhello\n%%EOF')
        self.assertEqual(status, 201)
        for method, suffix in [('GET', '/file'), ('DELETE', '')]:
            self.assertEqual((await self.request(method, f"/studies/attachments/{file['id']}{suffix}", user='bob'))[0], 404)
            self.assertEqual((await self.request(method, f"/studies/attachments/{file['id']}{suffix}", user=None))[0], 401)

    async def test_pdf_image_downloads_and_cleanup(self):
        topic = await self.topic()
        session = await self.session(topic['id'])
        pdf = b'%PDF-1.4\nhello\n%%EOF'
        status, a, _ = await self.upload(topic['id'], pdf, '../../notes.pdf', session['id'])
        self.assertEqual(status, 201, a)
        self.assertEqual(a['filename'], 'notes.pdf')
        self.assertNotIn('storage_name', a)
        status, body, headers = await self.request('GET', f"/studies/attachments/{a['id']}/file")
        self.assertEqual(status, 200)
        self.assertEqual(body, pdf)
        self.assertIn(b'attachment;', headers[b'content-disposition'])
        _, _, headers = await self.request('GET', f"/studies/attachments/{a['id']}/file", query={'preview': 'true'})
        self.assertIn(b'inline;', headers[b'content-disposition'])
        self.assertEqual(headers[b'cache-control'], b'private, no-store')
        for fmt in ['JPEG', 'PNG']:
            image = io.BytesIO(); Image.new('RGB', (10, 10)).save(image, format=fmt)
            status, data, _ = await self.upload(topic['id'], image.getvalue(), f'photo.{fmt.lower()}')
            self.assertEqual(status, 201, data)
            self.assertEqual(data['content_type'], 'image/jpeg' if fmt == 'JPEG' else 'image/png')
        self.assertEqual(len(list(Path(self.temp.name).iterdir())), 3)
        self.assertEqual((await self.request('DELETE', f"/studies/topics/{topic['id']}/sessions/{session['id']}"))[0], 204)
        self.assertEqual((await self.request('GET', f"/studies/attachments/{a['id']}/file"))[0], 404)
        self.assertEqual(len(list(Path(self.temp.name).iterdir())), 2)
        self.assertEqual((await self.request('DELETE', f"/studies/topics/{topic['id']}"))[0], 204)
        self.assertEqual(list(Path(self.temp.name).iterdir()), [])
        with self.Session() as db:
            self.assertEqual(db.query(StudyAttachment).count(), 0)

    async def test_upload_validation_and_cross_topic_session(self):
        one = await self.topic(); two = await self.topic('Other topic')
        session = await self.session(two['id'])
        self.assertEqual((await self.upload(one['id'], b'%PDF-1.4\n%%EOF', session_id=session['id']))[0], 404)
        for raw, expected in [(b'', 400), (b'<html>not an image</html>', 415), (b'%PDF-1.4\ntruncated', 415)]:
            self.assertEqual((await self.upload(one['id'], raw))[0], expected)
        with patch.object(studies, 'MAX_FILE_BYTES', 10):
            self.assertEqual((await self.upload(one['id'], b'x' * 11))[0], 413)
        self.assertEqual(list(Path(self.temp.name).iterdir()), [])

    async def test_summary_archiving_and_validation(self):
        one = await self.topic(); two = await self.topic('Archived')
        await self.session(one['id'])
        await self.request('PUT', f"/studies/topics/{two['id']}", {
            'title': two['title'], 'initial_review_date': '2026-12-01', 'archived': True})
        await self.topic('Other user', user='bob')
        status, summary, _ = await self.request('GET', '/studies/summary', query={'today': '2026-12-10'})
        self.assertEqual(status, 200, summary)
        self.assertEqual(summary['active_topics'], 1)
        self.assertEqual(summary['due_topics'], 1)
        self.assertEqual(summary['total_minutes'], 25)
        self.assertEqual(summary['results'], {'good': 1})
        self.assertEqual(summary['daily'], [{'date': '2026-12-03', 'sessions': 1, 'minutes': 25}])
        self.assertEqual((await self.request('POST', '/studies/topics', {'title': '   ', 'initial_review_date': '2026-12-03'}))[0], 422)
        for invalid in [{'duration_minutes': -1}, {'interval_days': 0}, {'result': 'unknown'}, {'studied_on': '9999-12-31'}]:
            data = {'studied_on': '2026-12-03', 'duration_minutes': 10, 'result': 'good', 'interval_days': 7, **invalid}
            self.assertEqual((await self.request('POST', f"/studies/topics/{one['id']}/sessions", data))[0], 422)
        self.assertEqual((await self.request('GET', '/studies/summary', user=None, query={'today': '2026-12-03'}))[0], 401)

    async def test_failed_database_commit_cleans_uploaded_bytes(self):
        topic = await self.topic()
        from sqlalchemy.orm import Session
        with patch.object(Session, 'commit', side_effect=RuntimeError('simulated failure')):
            with self.assertRaises(RuntimeError):
                await self.upload(topic['id'], b'%PDF-1.4\n%%EOF')
        self.assertEqual(list(Path(self.temp.name).iterdir()), [])
        with self.Session() as db:
            self.assertEqual(db.query(StudyAttachment).count(), 0)

    async def automatic_session(self, topic_id, studied_on, result='good'):
        status, session, _ = await self.request('POST', f'/studies/topics/{topic_id}/sessions', {
            'studied_on': studied_on, 'duration_minutes': 20, 'result': result,
            'scheduling_mode': 'automatic'})
        self.assertEqual(status, 201, session)
        self.assertEqual(session['scheduling_mode'], 'automatic')
        return session

    async def options(self, topic_id, studied_on, exclude=None):
        query = {'studied_on': studied_on}
        if exclude is not None:
            query['exclude_session_id'] = exclude
        status, options, _ = await self.request('GET', f'/studies/topics/{topic_id}/review-options', query=query)
        self.assertEqual(status, 200, options)
        return options

    async def test_automatic_preview_matches_save_and_successive_reviews_expand(self):
        topic = await self.topic()
        day = date(2026, 12, 3)
        previous_interval = 0
        for _ in range(3):
            preview = await self.options(topic['id'], day.isoformat())
            session = await self.automatic_session(topic['id'], day.isoformat())
            self.assertEqual(session['interval_days'], preview['options']['good']['interval_days'])
            self.assertGreater(session['interval_days'], previous_interval)
            _, current, _ = await self.request('GET', f"/studies/topics/{topic['id']}")
            self.assertEqual(current['next_review_date'], preview['options']['good']['next_review_date'])
            previous_interval = session['interval_days']
            day = date.fromisoformat(current['next_review_date'])
        self.assertEqual(preview['algorithm'], 'FSRS-6')
        self.assertEqual(preview['desired_retention'], 0.9)

    async def test_overdue_uses_actual_elapsed_time_without_inventing_reviews(self):
        topic = await self.topic()
        first = await self.automatic_session(topic['id'], '2026-12-03')
        due = date(2026, 12, 3) + timedelta(days=first['interval_days'])
        on_time = await self.options(topic['id'], due.isoformat())
        late_day = due + timedelta(days=10)
        late = await self.options(topic['id'], late_day.isoformat())
        self.assertEqual(late['overdue_days'], 10)
        self.assertEqual(late['elapsed_days'], first['interval_days'] + 10)
        self.assertGreater(late['options']['good']['interval_days'], on_time['options']['good']['interval_days'])
        self.assertLess(late['options']['again']['interval_days'], late['options']['good']['interval_days'])
        _, current, _ = await self.request('GET', f"/studies/topics/{topic['id']}")
        self.assertEqual(current['next_review_date'], due.isoformat())
        self.assertEqual(current['session_count'], 1)
        second = await self.automatic_session(topic['id'], late_day.isoformat(), 'again')
        self.assertEqual(second['interval_days'], late['options']['again']['interval_days'])
        _, current, _ = await self.request('GET', f"/studies/topics/{topic['id']}")
        self.assertEqual(current['next_review_date'], (late_day + timedelta(days=second['interval_days'])).isoformat())

    async def test_automatic_backdates_edits_and_deletions_replay_later_sessions(self):
        topic = await self.topic()
        first = await self.automatic_session(topic['id'], '2026-12-03')
        later = await self.automatic_session(topic['id'], '2026-12-15')
        backdated = await self.automatic_session(topic['id'], '2026-12-08', 'easy')
        _, sessions, _ = await self.request('GET', f"/studies/topics/{topic['id']}/sessions")
        updated = next(s for s in sessions if s['id'] == later['id'])
        self.assertNotEqual(updated['interval_days'], later['interval_days'])
        preview = await self.options(topic['id'], '2026-12-15', later['id'])
        self.assertEqual(updated['interval_days'], preview['options']['good']['interval_days'])
        self.assertEqual((await self.request('DELETE', f"/studies/topics/{topic['id']}/sessions/{backdated['id']}"))[0], 204)
        _, sessions, _ = await self.request('GET', f"/studies/topics/{topic['id']}/sessions")
        self.assertEqual(sessions[0]['interval_days'], later['interval_days'])
        status, _, _ = await self.request('PUT', f"/studies/topics/{topic['id']}/sessions/{first['id']}", {
            'studied_on': '2026-12-03', 'duration_minutes': 20, 'result': 'again', 'scheduling_mode': 'automatic'})
        self.assertEqual(status, 200)
        _, sessions, _ = await self.request('GET', f"/studies/topics/{topic['id']}/sessions")
        self.assertNotEqual(sessions[0]['interval_days'], later['interval_days'])
        for entry in sessions:
            self.assertEqual((await self.request('DELETE', f"/studies/topics/{topic['id']}/sessions/{entry['id']}"))[0], 204)
        _, current, _ = await self.request('GET', f"/studies/topics/{topic['id']}")
        self.assertEqual(current['next_review_date'], topic['initial_review_date'])

    async def test_manual_and_legacy_intervals_are_preserved(self):
        topic = await self.topic()
        # Simulates an existing record from before automatic scheduling existed.
        from backend.models import StudySession
        with self.Session() as db:
            legacy = StudySession(topic_id=topic['id'], studied_on=date(2026, 12, 1),
                                  duration_minutes=30, result='good', interval_days=9)
            db.add(legacy); db.commit(); legacy_id = legacy.id
        await self.automatic_session(topic['id'], '2026-12-15')
        _, sessions, _ = await self.request('GET', f"/studies/topics/{topic['id']}/sessions")
        old = next(s for s in sessions if s['id'] == legacy_id)
        self.assertEqual(old['interval_days'], 9)
        self.assertEqual(old['scheduling_mode'], 'manual')
        manual = await self.session(topic['id'], '2026-12-02', 17)
        self.assertEqual(manual['scheduling_mode'], 'manual')
        _, sessions, _ = await self.request('GET', f"/studies/topics/{topic['id']}/sessions")
        self.assertEqual(next(s for s in sessions if s['id'] == manual['id'])['interval_days'], 17)
        self.assertEqual((await self.request('DELETE', f"/studies/topics/{topic['id']}"))[0], 204)

    async def test_suggestion_ownership_validation_and_edit_position(self):
        topic = await self.topic(); other = await self.topic('Another')
        other_session = await self.automatic_session(other['id'], '2026-12-03')
        path = f"/studies/topics/{topic['id']}/review-options"
        for user, expected in [(None, 401), ('bob', 404)]:
            self.assertEqual((await self.request('GET', path, user=user, query={'studied_on': '2026-12-03'}))[0], expected)
        self.assertEqual((await self.request('GET', path, query={'studied_on': '2026-12-03', 'exclude_session_id': other_session['id']}))[0], 404)
        self.assertEqual((await self.request('GET', path, query={'studied_on': '9999-12-31'}))[0], 422)
        self.assertEqual((await self.request('POST', f"/studies/topics/{topic['id']}/sessions", {
            'studied_on': '2026-12-03', 'duration_minutes': 20, 'result': 'good', 'scheduling_mode': 'manual'}))[0], 422)
        first = await self.automatic_session(topic['id'], '2026-12-03')
        await self.automatic_session(topic['id'], '2026-12-03', 'easy')
        preview = await self.options(topic['id'], '2026-12-03', first['id'])
        self.assertIsNone(preview['elapsed_days'])
        self.assertEqual(preview['overdue_days'], 0)
        self.assertEqual(preview['options']['good']['interval_days'], first['interval_days'])
        # Explicit automatic mode ignores stale interval values sent by a client.
        status, entry, _ = await self.request('POST', f"/studies/topics/{topic['id']}/sessions", {
            'studied_on': '2026-12-20', 'duration_minutes': 20, 'result': 'hard',
            'scheduling_mode': 'automatic', 'interval_days': 3650})
        self.assertEqual(status, 201)
        self.assertLess(entry['interval_days'], 3650)

    async def test_txt_upload_preview_download_preserves_original_bytes(self):
        topic = await self.topic()
        variants = [
            b'Q: What does temperature change?\nA: Token probabilities.\n',
            b'\xef\xbb\xbfAnswer key\r\nTabs:\tkept\r\n',
            'Notes: café, 日本語, λ\n<b>This is plain text, not markup.</b>'.encode('utf-8'),
        ]
        for index, original in enumerate(variants):
            status, attachment, _ = await self.upload(topic['id'], original, f'answer-key-{index}.TXT')
            self.assertEqual(status, 201, attachment)
            self.assertEqual(attachment['content_type'], 'text/plain')
            self.assertEqual(attachment['size_bytes'], len(original))
            for preview in [False, True]:
                status, content, headers = await self.request('GET', f"/studies/attachments/{attachment['id']}/file", query={'preview': str(preview).lower()})
                self.assertEqual(status, 200)
                self.assertEqual(content, original)
                self.assertEqual(headers[b'content-type'], b'text/plain; charset=utf-8')
                self.assertEqual(headers[b'x-content-type-options'], b'nosniff')
                self.assertIn(b'inline;' if preview else b'attachment;', headers[b'content-disposition'])
            self.assertEqual((await self.request('GET', f"/studies/attachments/{attachment['id']}/file", user='bob'))[0], 404)
        self.assertEqual(len(list(Path(self.temp.name).iterdir())), len(variants))
        self.assertEqual((await self.request('DELETE', f"/studies/topics/{topic['id']}"))[0], 204)
        self.assertEqual(list(Path(self.temp.name).iterdir()), [])

    async def test_invalid_txt_files_are_rejected_without_leaving_uploads(self):
        topic = await self.topic()
        for content in [b'\xff\xfeinvalid', b'fake binary\x00data', b'escape\x1bcontrol', b'delete\x7fcontrol']:
            status, _, _ = await self.upload(topic['id'], content, 'answer-key.txt')
            self.assertEqual(status, 415)
        self.assertEqual((await self.upload(topic['id'], b'', 'empty.txt'))[0], 400)
        self.assertEqual((await self.upload(topic['id'], b'plain text', 'wrong.pdf'))[0], 415)
        with patch.object(studies, 'MAX_FILE_BYTES', 10):
            self.assertEqual((await self.upload(topic['id'], b'a' * 11, 'large.txt'))[0], 413)
        self.assertEqual(list(Path(self.temp.name).iterdir()), [])

    async def test_session_txt_attachment_is_listed_and_deleted_with_session(self):
        topic = await self.topic()
        session = await self.session(topic['id'])
        status, attachment, _ = await self.upload(topic['id'], b'Answer key', 'answers.txt', session_id=session['id'])
        self.assertEqual(status, 201)
        self.assertEqual(attachment['session_id'], session['id'])
        _, files, _ = await self.request('GET', f"/studies/topics/{topic['id']}/attachments")
        self.assertEqual([file['id'] for file in files], [attachment['id']])
        self.assertEqual((await self.request('DELETE', f"/studies/topics/{topic['id']}/sessions/{session['id']}"))[0], 204)
        self.assertEqual(list(Path(self.temp.name).iterdir()), [])

    async def test_edit_typed_answer_keeps_identity_and_session_link(self):
        topic = await self.topic(); session = await self.session(topic['id'])
        _, key, _ = await self.upload(topic['id'], b'Original answer', 'my-answers.txt', session_id=session['id'])
        old_files = set(Path(self.temp.name).iterdir())
        answer = 'Updated answer: café and λ.\n<b>Plain text</b>\n'
        status, edited, _ = await self.request('PUT', f"/studies/attachments/{key['id']}/text", {'text': answer})
        self.assertEqual(status, 200, edited)
        for field in ['id', 'topic_id', 'session_id', 'filename', 'created_at']:
            self.assertEqual(edited[field], key[field])
        self.assertEqual(edited['size_bytes'], len(answer.encode('utf-8')))
        self.assertEqual(len(list(Path(self.temp.name).iterdir())), 1)
        self.assertTrue(all(not path.exists() for path in old_files))
        _, content, _ = await self.request('GET', f"/studies/attachments/{key['id']}/file")
        self.assertEqual(content, answer.encode('utf-8'))
        _, files, _ = await self.request('GET', f"/studies/topics/{topic['id']}/attachments")
        self.assertEqual(len(files), 1)

    async def test_text_editor_authentication_and_validation(self):
        topic = await self.topic()
        _, key, _ = await self.upload(topic['id'], b'Original', 'answers.txt')
        path = f"/studies/attachments/{key['id']}/text"
        for user, expected in [(None, 401), ('bob', 404)]:
            self.assertEqual((await self.request('PUT', path, {'text': 'Updated'}, user=user))[0], expected)
        for value in ['', '   \n', 'x' * 50001]:
            self.assertEqual((await self.request('PUT', path, {'text': value}))[0], 422)
        self.assertEqual((await self.request('PUT', path, {'text': 'binary\x00data'}))[0], 415)
        _, pdf, _ = await self.upload(topic['id'], b'%PDF-1.4\n%%EOF')
        self.assertEqual((await self.request('PUT', f"/studies/attachments/{pdf['id']}/text", {'text': 'Updated'}))[0], 415)
        self.assertEqual((await self.request('GET', f"/studies/attachments/{key['id']}/file"))[1], b'Original')
        self.assertEqual(len(list(Path(self.temp.name).iterdir())), 2)

    async def test_failed_text_edit_preserves_original_file_and_metadata(self):
        topic = await self.topic()
        _, key, _ = await self.upload(topic['id'], b'Keep original', 'answers.txt')
        original_files = set(Path(self.temp.name).iterdir())
        from sqlalchemy.orm import Session
        with patch.object(Session, 'commit', side_effect=RuntimeError('simulated failure')):
            with self.assertRaises(RuntimeError):
                await self.request('PUT', f"/studies/attachments/{key['id']}/text", {'text': 'Replacement'})
        self.assertEqual(set(Path(self.temp.name).iterdir()), original_files)
        self.assertEqual((await self.request('GET', f"/studies/attachments/{key['id']}/file"))[1], b'Keep original')

    async def test_missing_file_and_individual_attachment_deletion(self):
        topic = await self.topic()
        _, a, _ = await self.upload(topic['id'], b'%PDF-1.4\n%%EOF')
        for path in Path(self.temp.name).iterdir():
            path.unlink()
        self.assertEqual((await self.request('GET', f"/studies/attachments/{a['id']}/file"))[0], 404)
        self.assertEqual((await self.request('DELETE', f"/studies/attachments/{a['id']}"))[0], 204)
        self.assertEqual((await self.request('GET', f"/studies/topics/{topic['id']}/attachments"))[1], [])


if __name__ == '__main__':
    unittest.main()
