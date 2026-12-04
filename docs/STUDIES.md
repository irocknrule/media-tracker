# Active Recall Studies

Open **Active Recall Studies** from the React Home page, or visit `/studies` after logging in.

## Workflow

1. Create a topic with a subject, source/reference, notes, and start date. A topic with no sessions is due on its start date. Log the initial study as your first session to get the first suggested review date.
2. Use **Due today** for active topics whose review date is today or earlier. **All topics** includes active topics scheduled for later. Search by topic title, subject, or notes; filter by subject.
3. Recall the topic without looking at your notes. Log the actual study date, minutes, recall result, knowledge gaps, and session notes. Choose **Again** if you forgot or needed to look up the answer, **Hard** if you recalled with difficulty, **Good** if you recalled with some effort, or **Easy** if you recalled confidently.
4. **Automatic suggestions** is the default for new sessions. A live preview shows the suggested next date for the session you are about to log. It changes with your recall result, date, and prior history. The server recalculates the interval when saving; it does not trust a client-supplied suggestion.
5. To override a suggestion, select **Choose my own interval** and enter the number of days. Existing sessions from the fixed-interval version retain their intervals and appear as manual sessions. All actual ratings, including manual sessions, still inform future memory estimates.
6. The chronologically latest session determines the topic's next due date. Backdated entries, edits, and deletions replay the chronological history and update subsequent automatic intervals. Manual intervals remain intact. Same-date reviews use creation order (and ID to break ties). Deleting every session restores the topic's start date.
7. **Missed reviews:** a topic remains overdue instead of silently moving into the future. No completed review, failure, or catch-up session is invented. When you return, suggestions account for the actual elapsed calendar days. Successful recall after a longer gap can justify a longer interval; forgetting leads to a different, typically shorter interval. The saved next review is relative to the date you actually reviewed, not the date you missed. Date-sensitive queue counts refresh when the local calendar day changes while the page remains open.
8. Use **Progress** for session totals, minutes, recall result counts, and daily activity. Totals include archived topics. Archive topics to remove them from the review queue while preserving history.

## Research and scheduler choices

The feature uses the maintained [py-fsrs package](https://github.com/open-spaced-repetition/py-fsrs), pinned to **fsrs 6.3.4**, implementing **FSRS-6** with its default population parameters and a **90% desired recall** setting. It adapts memory state to the topic's actual rating history and elapsed days; it does not train personalized model parameters. The target is a model estimate, not a guaranteed outcome.

There is no universal research-backed 1–3–7–30-day schedule. [Cepeda et al. (2008), *Spacing Effects in Learning: A Temporal Ridgeline of Optimal Retention*](https://digitalcommons.usf.edu/psy_facpub/1766/) found that useful spacing depends on how long the information needs to be retained. [The FSRS algorithm documentation](https://github.com/open-spaced-repetition/awesome-fsrs/wiki/The-Algorithm#fsrs-6) describes its memory model and elapsed-time calculations. These sources support spaced practice and informed scheduling; they do not establish exact dates for every learner or subject.

FSRS is designed around small recall items. For topic-level study, use focused topics that you can assess consistently (one concept or a small group of closely related questions). Broad chapter-level self-ratings are a rough application of that model.

This app records calendar dates rather than precise timestamps. Each date is represented internally by a fixed UTC noon anchor, so daylight saving changes and browser time zones do not shift the entered study day. Minute-level learning and relearning steps are disabled: suggestions are at least **1 day** and at most **3,650 days**. Random interval fuzzing is disabled so previews and saved results agree. A failed recall can benefit from another practice attempt within the same session; this daily tracker does not schedule minute-level reminders. There are no notifications or background jobs.

Automatic/manual metadata lives in a new `study_review_schedules` table; existing tables require no altered columns. FastAPI's normal table creation creates it on restart. Existing manual schedules and attachment files are preserved. Schedules and ratings stay on the backend; FSRS makes no network requests and does not send notes to a service.

Topics and sessions support editing and deletion. Deleting a session also deletes files attached specifically to it. Deleting a topic permanently removes its sessions and all attachments. The interface asks for confirmation before deletion.

## Notes and answer keys

You can **type answers directly** or **upload files**. After selecting a saved topic, click **Type answer key**, enter a name and your answers, and choose **Save answer key**. Typed answers are stored as private downloadable TXT attachments. You can associate them with the topic or a saved recall session. They stay hidden until you choose **Preview** or **Edit text**. The editor supports up to 50,000 characters; canceling discards the unsaved draft.

Use **Edit text** on any TXT answer key to change it without creating another copy. The file's identity, name, and topic/session association are preserved. Editing writes the new text as UTF-8; downloading an unedited uploaded file still returns its original bytes. Longer uploaded TXT files can be previewed/downloaded but should be edited outside the app. The upload option remains available alongside the text editor.

Save a topic and select it from the topic list. Use **Upload notes or answer key** directly below the topic description, or the **Notes & answer keys** panel above the recall form. In that panel, select **Topic notes** or a saved recall session, then **Upload files**. Multiple files can be selected. Each file may be up to **20 MB**. PDF, JPEG, PNG, and plain-text TXT are supported; the server checks the file contents. TXT files must use UTF-8 encoding (an optional UTF-8 BOM is accepted). Binary data and unsupported control characters are rejected. Files keep their original bytes, encoding, and line endings for download. Uploading the same file twice creates two attachments. Files are preserved as originals, with no OCR, conversion, or compression.

Use **Preview** to view an image, PDF, or TXT answer key, or **Download** to retrieve the original file. TXT previews display escaped plain text with preserved line breaks; HTML-like content is never rendered as markup. Keep questions in the visible topic notes and answers in an attachment; attachment contents remain closed until you select **Preview**. If your browser does not support inline PDF viewing, download it instead. Delete an old attachment and upload a new file to replace it.

The Studies API authenticates every request and restricts topics, sessions, and files to their owner. Uploads are not served from a public static directory. Both preview and download use authenticated requests. Users of the older app's shared media records can continue to use those independently; Studies records are per user.

Partial multi-file upload failures keep successfully uploaded files, report the count, and allow retrying the remaining files.

## Storage and deployment

The existing FastAPI startup creates the Studies tables (`study_topics`, `study_sessions`, `study_attachments`, `study_review_schedules`). Existing tables and records are not changed. Restart the backend and rebuild/restart the React frontend to enable the feature:

```bash
docker compose up -d --build backend frontend-react
```

For development, run the usual backend and `npm run dev` from `frontend-react`. Install/update backend dependencies with `pip install -r requirements.txt`; adaptive scheduling adds the pinned `fsrs==6.3.4` package. Docker builds install it automatically.

Files default to **`data/study_uploads/`**, under the existing Docker `/app/data` volume. Database records contain file metadata; bytes are stored separately with generated filenames. The configured Docker `DATA_DIR` must be persisted and backed up. `STUDY_UPLOAD_DIR` can override storage in a local environment; with Docker, keep it inside a mounted persistent volume. The upload folder and backup ZIP files are ignored by Git.

If you deploy behind an additional reverse proxy, allow request bodies of at least 21 MB for multipart uploads. The app's default frontend talks directly to the backend, so its Nginx does not handle API uploads.

## Backup and restore

Older database-only backup scripts do **not** include attachments. To create a full SQLite snapshot plus every referenced study attachment:

```bash
python scripts/backup-studies.py --output backups/media-tracker-with-notes.zip
```

Use a new output filename for each backup; existing archives are never overwritten. The command uses `DATABASE_URL` (default `sqlite:///./data/media_tracker.db`) and `STUDY_UPLOAD_DIR`. Explicit `--database` and `--uploads` paths are also supported. The ZIP contains `data/media_tracker.db` and `data/study_uploads/`. It includes the entire database, including other tracker features and users.

Pause writes/uploads/deletions while backing up so the database snapshot and files stay consistent. The script aborts if an attachment is missing. Inside Docker, for example:

```bash
docker compose exec backend python scripts/backup-studies.py --output /app/data/backups/media-tracker-with-notes.zip
```

To restore, stop the backend, preserve the current data directory as a fallback, and extract both the database and upload folder to their configured locations. For a custom Docker `DATA_DIR`, restore the ZIP's `data/` contents into that directory. Never restore only the database if attachments are needed. Restart the backend afterward. Backup archives contain private data and should be stored accordingly.

## Verification

```bash
python -m unittest discover -s tests -v
cd frontend-react
npm run build
```

The automated tests exercise the actual Studies ASGI API with an in-memory SQLite database, real JWT validation, foreign keys enabled, and a temporary upload folder. They cover successive adaptive intervals, late reviews, preview/save agreement, chronological replay after edits/deletions, legacy/manual interval preservation, summaries, authentication, ownership, valid/invalid/oversized files, preview/download bytes, cleanup, and database-plus-attachment backups. They never initialize the personal database.
