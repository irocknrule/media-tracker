import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import { studyService as service } from '../services/studyService';
import { getErrorMessage } from '../utils/errorHandler';
import './Studies.css';

const localDate = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
};
const displayDate = value => value ? new Date(`${value}T12:00:00`).toLocaleDateString() : 'Never';
const sourceLink = value => {
  try { const url = new URL(value); return ['http:', 'https:'].includes(url.protocol) ? url : null; }
  catch { return null; }
};
const readableDate = value => value ? new Date(`${value}T12:00:00`).toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' }) : 'Not studied yet';
const newTopic = () => ({ title: '', subject: '', source: '', notes: '', archived: false, initial_review_date: localDate() });
const newSession = () => ({ studied_on: localDate(), duration_minutes: 20, result: 'good', scheduling_mode: 'automatic', interval_days: 7, notes: '', knowledge_gaps: '' });
const resultLabels = { again: 'Again — could not recall', hard: 'Hard — recalled with difficulty', good: 'Good — recalled with some effort', easy: 'Easy — recalled confidently' };
const topicPayload = t => Object.fromEntries(Object.keys(newTopic()).map(key => [key, t[key]]));

export default function Studies() {
  const navigate = useNavigate();
  const { logout } = useAuth();
  const [topics, setTopics] = useState([]);
  const [summary, setSummary] = useState(null);
  const [reviewOptions, setReviewOptions] = useState(null);
  const [suggestionLoading, setSuggestionLoading] = useState(false);
  const [suggestionError, setSuggestionError] = useState('');
  const [today, setToday] = useState(localDate);
  const [selectedId, setSelectedId] = useState(null);
  const [sessions, setSessions] = useState([]);
  const [attachments, setAttachments] = useState([]);
  const [tab, setTab] = useState('due');
  const [search, setSearch] = useState('');
  const [subject, setSubject] = useState('');
  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [topicForm, setTopicForm] = useState(null);
  const [editingTopicId, setEditingTopicId] = useState(null);
  const [sessionForm, setSessionForm] = useState(newSession);
  const [editingSessionId, setEditingSessionId] = useState(null);
  const [uploadSessionId, setUploadSessionId] = useState('');
  const [preview, setPreview] = useState(null);
  const [textEditor, setTextEditor] = useState(null);
  const [confirmation, setConfirmation] = useState(null);
  const fileInput = useRef(null);
  const suggested = reviewOptions?.options[sessionForm.result];
  const selected = topics.find(t => t.id === selectedId);
  const topicSource = sourceLink(selected?.source);

  useEffect(() => {
    let active = true;
    setLoading(true);
    Promise.all([service.topics(), service.summary(today)])
      .then(([rows, stats]) => { if (active) { setTopics(rows); setSummary(stats); } })
      .catch(err => { if (active) setError(getErrorMessage(err)); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [revision, today]);

  useEffect(() => {
    let active = true;
    if (!selectedId) { setSessions([]); setAttachments([]); return; }
    setDetailLoading(true);
    Promise.all([service.sessions(selectedId), service.attachments(selectedId)])
      .then(([history, files]) => { if (active) { setSessions(history); setAttachments(files); } })
      .catch(err => { if (active) setError(getErrorMessage(err)); })
      .finally(() => { if (active) setDetailLoading(false); });
    return () => { active = false; };
  }, [selectedId, revision]);

  useEffect(() => {
    let active = true;
    setReviewOptions(null); setSuggestionError('');
    if (!selectedId || !sessionForm.studied_on) { setSuggestionLoading(false); return undefined; }
    setSuggestionLoading(true);
    service.reviewOptions(selectedId, sessionForm.studied_on, editingSessionId)
      .then(options => { if (active) setReviewOptions(options); })
      .catch(err => { if (active) setSuggestionError(getErrorMessage(err)); })
      .finally(() => { if (active) setSuggestionLoading(false); });
    return () => { active = false; };
  }, [selectedId, sessionForm.studied_on, editingSessionId, revision]);

  useEffect(() => {
    const refreshDate = () => setToday(localDate());
    const timer = setInterval(refreshDate, 60000);
    window.addEventListener('focus', refreshDate);
    return () => { clearInterval(timer); window.removeEventListener('focus', refreshDate); };
  }, []);

  useEffect(() => () => { if (preview) URL.revokeObjectURL(preview.url); }, [preview]);
  useEffect(() => {
    if (!preview && !confirmation) return undefined;
    const close = e => { if (e.key === 'Escape') { setPreview(null); setConfirmation(null); } };
    document.addEventListener('keydown', close);
    return () => document.removeEventListener('keydown', close);
  }, [preview, confirmation]);

  const run = async (action, message) => {
    setBusy(true); setError(''); setNotice('');
    try { await action(); setNotice(message); setRevision(r => r + 1); }
    catch (err) { setError(getErrorMessage(err) || 'Something went wrong. Please try again.'); }
    finally { setBusy(false); }
  };
  const choose = id => {
    setSelectedId(id); setSessionForm(newSession()); setEditingSessionId(null);
    setUploadSessionId(''); setTopicForm(null); setTextEditor(null); setError(''); setNotice('');
  };
  const saveTopic = e => {
    e.preventDefault();
    run(async () => {
      const row = editingTopicId ? await service.updateTopic(editingTopicId, topicForm) : await service.createTopic(topicForm);
      choose(row.id); setTab('topics'); setTopicForm(null);
    }, 'Topic saved.');
  };
  const saveSession = e => {
    e.preventDefault();
    run(async () => {
      const payload = { ...sessionForm };
      if (payload.scheduling_mode === 'automatic') delete payload.interval_days;
      if (editingSessionId) await service.updateSession(selectedId, editingSessionId, payload);
      else await service.createSession(selectedId, payload);
      setSessionForm(newSession()); setEditingSessionId(null);
    }, 'Recall session saved. Review dates recalculated from your recall history.');
  };
  const upload = async e => {
    const files = Array.from(e.target.files || []);
    e.target.value = '';
    if (!files.length) return;
    await run(async () => {
      let uploaded = 0;
      for (const file of files) {
        try { await service.upload(selectedId, file, uploadSessionId); uploaded += 1; }
        catch (err) {
          setRevision(r => r + 1);
          throw new Error(`${uploaded} of ${files.length} files uploaded. ${file.name}: ${getErrorMessage(err)}. You can retry the remaining files.`);
        }
      }
    }, `${files.length} attachment${files.length > 1 ? 's' : ''} uploaded.`);
  };
  const openFile = async (attachment, inline) => {
    setBusy(true); setError('');
    try {
      const blob = await service.file(attachment.id, inline);
      const url = URL.createObjectURL(blob);
      if (inline) setPreview({ ...attachment, url, text: attachment.content_type === 'text/plain' ? await blob.text() : null });
      else {
        const a = document.createElement('a'); a.href = url; a.download = attachment.filename;
        document.body.appendChild(a); a.click(); a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
      }
    } catch (err) {
      let message = 'Could not load the attachment. Please retry.';
      if (err.response?.data instanceof Blob) {
        try { message = JSON.parse(await err.response.data.text()).detail || message; } catch { /* Keep fallback. */ }
      } else message = getErrorMessage(err) || message;
      setError(message);
    } finally { setBusy(false); }
  };
  const writeAnswerKey = () => {
    setTextEditor({ id: null, filename: 'answer-key.txt', text: '', sessionId: uploadSessionId });
    document.getElementById('study-answer-keys')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };
  const editAnswerKey = async attachment => {
    setBusy(true); setError('');
    try {
      const blob = await service.file(attachment.id);
      const text = await blob.text();
      if (text.length > 50000) throw new Error('This file is too long for the editor. Download and edit the original file instead.');
      setTextEditor({ id: attachment.id, filename: attachment.filename, text, sessionId: attachment.session_id || '' });
      document.getElementById('study-answer-keys')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (err) { setError(getErrorMessage(err)); }
    finally { setBusy(false); }
  };
  const saveAnswerKey = e => {
    e.preventDefault();
    if (!textEditor.text.trim()) { setError('Enter your answers before saving.'); return; }
    run(async () => {
      if (textEditor.id) await service.updateTextAnswer(textEditor.id, textEditor.text);
      else {
        let filename = textEditor.filename.trim() || 'answer-key.txt';
        if (!filename.toLowerCase().endsWith('.txt')) filename += '.txt';
        const file = new File([textEditor.text], filename, { type: 'text/plain' });
        await service.upload(selectedId, file, textEditor.sessionId);
      }
      setTextEditor(null);
    }, 'Answer key saved. Open Preview when you are ready to check your answers.');
  };
  const askDelete = (message, action) => setConfirmation({ message, action });
  const shown = topics.filter(t =>
    (tab === 'due' ? !t.archived && t.next_review_date <= today : tab === 'archived' ? t.archived : !t.archived) &&
    (!subject || t.subject === subject) && `${t.title} ${t.subject} ${t.notes}`.toLowerCase().includes(search.toLowerCase()));
  const topicField = (key, value) => setTopicForm(f => ({ ...f, [key]: value }));
  const sessionField = (key, value) => setSessionForm(f => ({ ...f, [key]: value }));

  return <div className="studies-page">
    <header className="study-header">
      <div><button onClick={() => navigate('/')} className="study-link">← Home</button><h1>🧠 Active Recall Studies</h1><p>Recall what you know. Capture the gaps. Come back stronger.</p></div>
      <button onClick={logout} disabled={busy}>Log out</button>
    </header>
    {error && <div role="alert" className="study-alert error">{error}<button aria-label="Dismiss error" onClick={() => setError('')}>×</button></div>}
    {notice && <div role="status" className="study-alert success">{notice}<button aria-label="Dismiss notification" onClick={() => setNotice('')}>×</button></div>}
    <div className="study-stats" aria-label="Study totals">
      {[['Due for review', summary?.due_topics], ['Active topics', summary?.active_topics], ['Recall sessions', summary?.total_sessions], ['Minutes studied', summary?.total_minutes]].map(([label, value]) => <div className="study-stat" key={label}><strong>{value ?? '—'}</strong><span>{label}</span></div>)}
    </div>
    <nav className="study-toolbar" aria-label="Study views">
      <div className="study-tabs">{[['due', 'Due today'], ['topics', 'All topics'], ['progress', 'Progress'], ['archived', 'Archived']].map(([key, label]) => <button key={key} aria-pressed={tab === key} className={tab === key ? 'selected' : ''} onClick={() => setTab(key)}>{label}</button>)}</div>
      <button className="primary" disabled={busy} onClick={() => { setEditingTopicId(null); setTopicForm(newTopic()); }}>+ New topic</button>
    </nav>
    {topicForm && <section className="study-panel"><h2>{editingTopicId ? 'Edit topic' : 'New topic'}</h2><form onSubmit={saveTopic}>
      <fieldset disabled={busy} className="study-fields">
        <label>Topic title<input required maxLength={200} value={topicForm.title} onChange={e => topicField('title', e.target.value)} placeholder="e.g. Cellular respiration" /></label>
        <div className="study-row"><label>Subject<input maxLength={100} value={topicForm.subject} onChange={e => topicField('subject', e.target.value)} placeholder="e.g. Biology" /></label><label>Start date<input type="date" required min="1900-01-01" max="2100-12-31" value={topicForm.initial_review_date} onChange={e => topicField('initial_review_date', e.target.value)} /></label></div>
        <label>Source or reference<input maxLength={2000} value={topicForm.source} onChange={e => topicField('source', e.target.value)} placeholder="Book, chapter, course, or URL" /></label>
        <label>Topic notes<textarea rows={4} maxLength={50000} value={topicForm.notes} onChange={e => topicField('notes', e.target.value)} /></label>
        {editingTopicId && <small>Log your first study session to get a suggested review date. Later sessions adjust the schedule automatically.</small>}
        <small>Save the topic first, then use Upload notes or answer key. Supports PDF, JPG, PNG, and TXT. You can also type an answer key directly.</small>
        <div className="study-actions"><button className="primary" type="submit">{busy ? 'Saving…' : 'Save topic'}</button><button type="button" onClick={() => setTopicForm(null)}>Cancel</button></div>
      </fieldset>
    </form></section>}
    {tab === 'progress' ? <section className="study-panel"><h2>Your progress</h2><p>Totals include archived topics. Recall results are self-assessments.</p>
      <div className="study-result-grid">{Object.entries(resultLabels).map(([key, label]) => <div className={`study-result ${key}`} key={key}><strong>{summary?.results[key] || 0}</strong><span>{label}</span></div>)}</div>
      <h3>Daily study activity</h3>{!summary?.daily.length ? <p className="study-empty">Log your first recall session to start your history.</p> : <div className="study-table"><table><thead><tr><th>Date</th><th>Sessions</th><th>Minutes</th><th>Study time</th></tr></thead><tbody>{[...summary.daily].reverse().map(day => <tr key={day.date}><td>{displayDate(day.date)}</td><td>{day.sessions}</td><td>{day.minutes}</td><td><meter aria-label={`Minutes studied ${day.date}`} min={0} max={Math.max(...summary.daily.map(d => d.minutes), 1)} value={day.minutes} /></td></tr>)}</tbody></table></div>}
    </section> : <div className="study-layout">
      <section className="study-panel study-list"><h2>{tab === 'due' ? 'Ready for recall' : tab === 'archived' ? 'Archived topics' : 'Your topics'}</h2>
        <label>Search topics<input type="search" value={search} onChange={e => setSearch(e.target.value)} placeholder="Search titles, subjects, or notes" /></label>
        <label>Subject<select value={subject} onChange={e => setSubject(e.target.value)}><option value="">All subjects</option>{[...new Set(topics.map(t => t.subject).filter(Boolean))].sort().map(s => <option key={s}>{s}</option>)}</select></label>
        {loading && <p role="status">Loading topics…</p>}
        {!loading && !shown.length && <p className="study-empty">{topics.length ? 'No topics in this view. Try All topics or change your filters.' : 'Add a topic to begin. Save a topic, then upload an answer key, text notes, PDF, or photo.'}</p>}
        {shown.map(topic => <button disabled={busy} key={topic.id} className={`study-topic ${selectedId === topic.id ? 'active' : ''}`} onClick={() => choose(topic.id)}>
          <span className="study-subject">{topic.subject || 'General'}</span><strong>{topic.title}</strong>
          <span className={!topic.archived && topic.next_review_date < today ? 'study-overdue' : ''}>{topic.archived ? 'Archived · ' : topic.next_review_date < today ? 'Overdue · ' : ''}Review {displayDate(topic.next_review_date)}</span>
          <small>{topic.session_count} sessions · {topic.total_minutes} min</small>
        </button>)}
      </section>
      <div className="study-detail">{!selected ? <section className="study-panel study-empty"><h2>Make room for what sticks.</h2><p>Select a topic to log recall, review your history, or open your notes.</p></section> : <>
        <section className="study-panel study-topic-overview" aria-label="Topic overview">
          <div className="study-section-heading study-topic-heading"><div><span className="study-subject">{selected.subject || 'General'}</span><h2>{selected.title}</h2></div><button disabled={busy} onClick={() => { setEditingTopicId(selected.id); setTopicForm(topicPayload(selected)); window.scrollTo({ top: 0, behavior: 'smooth' }); }}>Edit topic</button></div>
          <dl className="study-topic-dates">
            <div><dt>Next review</dt><dd className={!selected.archived && selected.next_review_date < today ? 'study-overdue' : ''}>{readableDate(selected.next_review_date)}</dd></div>
            <div><dt>Last studied</dt><dd>{readableDate(selected.last_studied_on)}</dd></div>
          </dl>
          {!selected.archived && selected.next_review_date < today && <p className="study-topic-guidance study-overdue">Overdue — review when you can. Your next suggestion will account for the delay.</p>}
          {!selected.session_count && <p className="study-topic-guidance">Complete your first recall session below to get a suggested review date.</p>}
          {selected.source && <div className="study-topic-source"><span className="study-topic-label">Source</span>{topicSource ? <div><a href={topicSource.href} target="_blank" rel="noreferrer" title={selected.source}>{/(^|\.)(youtube\.com|youtu\.be)$/.test(topicSource.hostname) ? 'Watch lecture' : 'Open study material'} <span aria-hidden="true">↗</span></a><span className="study-source-host">{topicSource.hostname.replace(/^www\./, '')}</span></div> : <p>{selected.source}</p>}</div>}
          {selected.notes && <section className="study-topic-prompts" aria-label="Recall prompts and notes"><h3>Recall prompts & notes</h3><div className="study-topic-prompt-text">{selected.notes}</div></section>}
          <footer className="study-topic-footer">
            <div className="study-actions"><button className="primary" disabled={busy || detailLoading} onClick={() => { setUploadSessionId(''); fileInput.current?.click(); }}>Upload notes or answer key</button><button disabled={busy || detailLoading} onClick={writeAnswerKey}>Type answer key</button></div>
            <div className="study-actions study-topic-manage"><button disabled={busy} onClick={() => run(() => service.updateTopic(selected.id, { ...topicPayload(selected), archived: !selected.archived }), selected.archived ? 'Topic restored.' : 'Topic archived.')}>{selected.archived ? 'Restore topic' : 'Archive topic'}</button><button className="danger" disabled={busy} onClick={() => askDelete('Delete this topic, all its sessions, and every attached file? This cannot be undone.', () => run(async () => { await service.deleteTopic(selected.id); setSelectedId(null); setTopicForm(null); }, 'Topic deleted.'))}>Delete topic</button></div>
          </footer>
        </section>
        <section className="study-panel" id="study-answer-keys"><h2>Notes & answer keys</h2><p>Type an answer key or upload a file. Open saved answers after attempting recall. PDF, JPG, PNG, or TXT · Up to 20 MB per file.</p>
          <div className="study-upload"><label>Attach to<select value={uploadSessionId} disabled={busy || detailLoading} onChange={e => setUploadSessionId(e.target.value)}><option value="">Topic notes</option>{sessions.map(s => <option key={s.id} value={s.id}>{displayDate(s.studied_on)} · {s.result} · {s.duration_minutes} min · #{s.id}</option>)}</select></label>
            <input ref={fileInput} aria-label="Upload study notes or answer keys" type="file" accept=".pdf,.jpg,.jpeg,.png,.txt" multiple hidden onChange={upload} /><button className="primary" disabled={busy || detailLoading} onClick={() => fileInput.current?.click()}>{busy ? 'Working…' : 'Upload files'}</button><button disabled={busy || detailLoading} onClick={writeAnswerKey}>Type answer key</button></div>
          {textEditor && <form className="study-answer-editor" onSubmit={saveAnswerKey}>
            <h3>{textEditor.id ? 'Edit answer key' : 'Type your answer key'}</h3>
            <fieldset className="study-fields" disabled={busy}>
              <label>Answer key name<input required maxLength={200} value={textEditor.filename} disabled={!!textEditor.id} onChange={e => setTextEditor(f => ({ ...f, filename: e.target.value }))} /></label>
              {!textEditor.id && <label>Save answer key to<select value={textEditor.sessionId} onChange={e => setTextEditor(f => ({ ...f, sessionId: e.target.value }))}><option value="">Topic notes</option>{sessions.map(s => <option key={s.id} value={s.id}>{displayDate(s.studied_on)} · Session #{s.id}</option>)}</select></label>}
              <label>Answers / answer key<textarea autoFocus required rows={8} maxLength={50000} value={textEditor.text} onChange={e => setTextEditor(f => ({ ...f, text: e.target.value }))} placeholder="Type or paste your reference answers here…" /></label>
              <small>{textEditor.text.length.toLocaleString()} / 50,000 characters. Saved as a downloadable TXT note; answers stay hidden until Preview or Edit.</small>
              <div className="study-actions"><button type="submit" className="primary">{busy ? 'Saving…' : 'Save answer key'}</button><button type="button" onClick={() => setTextEditor(null)}>Cancel</button></div>
            </fieldset>
          </form>}

          {detailLoading ? <p>Loading attachments…</p> : !attachments.length ? <p className="study-empty">No answer keys yet. Type your answers above or upload a TXT file, PDF, or photo. Files stay closed until you choose Preview.</p> : <ul className="study-files">{attachments.map(a => <li key={a.id}><div><strong>{a.filename}</strong><small>{(a.size_bytes / 1024 / 1024).toFixed(2)} MB · {a.session_id ? `Session #${a.session_id}` : 'Topic notes'}</small></div><div className="study-actions"><button disabled={busy} onClick={() => openFile(a, true)}>Preview</button>{a.content_type === 'text/plain' && <button disabled={busy} onClick={() => editAnswerKey(a)}>Edit text</button>}<button disabled={busy} onClick={() => openFile(a, false)}>Download</button><button className="danger" disabled={busy} onClick={() => askDelete(`Permanently delete ${a.filename}?`, () => run(async () => { await service.deleteAttachment(a.id); if (textEditor?.id === a.id) setTextEditor(null); }, 'Attachment deleted.'))}>Delete</button></div></li>)}</ul>}
        </section>
        <section className="study-panel"><h2>{editingSessionId ? 'Edit recall session' : 'Log a recall session'}</h2><p>Try recalling without your notes first, then record what was missing.</p>
          <form onSubmit={saveSession}><fieldset className="study-fields" disabled={busy || detailLoading}>
            <div className="study-row"><label>Study date<input type="date" required min="1900-01-01" max={today} value={sessionForm.studied_on} onChange={e => sessionField('studied_on', e.target.value)} /></label><label>Duration (minutes)<input type="number" required min={1} max={1440} value={sessionForm.duration_minutes} onChange={e => sessionField('duration_minutes', e.target.value === '' ? '' : Number(e.target.value))} /></label></div>
            <div className="study-row"><label>Recall result<select value={sessionForm.result} onChange={e => sessionField('result', e.target.value)}>{Object.entries(resultLabels).map(([key, text]) => <option value={key} key={key}>{text}</option>)}</select></label><label>Review scheduling<select value={sessionForm.scheduling_mode} onChange={e => setSessionForm(f => ({ ...f, scheduling_mode: e.target.value, interval_days: suggested?.interval_days || f.interval_days }))}><option value="automatic">Automatic suggestions</option><option value="manual">Choose my own interval</option></select></label></div>
            <div className="study-suggestion" role="status" aria-live="polite">
              {suggestionLoading ? <p>Calculating your suggested review…</p> : suggestionError ? <p>Could not calculate a suggestion: {suggestionError} <button type="button" onClick={() => setRevision(r => r + 1)}>Retry</button></p> : suggested && <>
                <strong>Suggested after this session: {displayDate(suggested.next_review_date)} · {suggested.interval_days} day{suggested.interval_days === 1 ? '' : 's'}</strong>
                <p>Based on your recall history, selected result, and actual time between sessions. Future sessions will update this suggestion.</p>
                {reviewOptions.overdue_days > 0 && <p>This study date is {reviewOptions.overdue_days} day{reviewOptions.overdue_days === 1 ? '' : 's'} past the previous due date. That delay is included in the calculation.</p>}
              </>}
              <small>FSRS · 90% target recall · Estimates for small, specific topics. Choose Again if you needed to look up the answer.</small>
              <details><summary>How review suggestions work</summary><p>Spaced practice supports longer retention, but there is no single ideal schedule for every topic. Suggestions use your recorded recall results and actual gaps between sessions. The 90% target is a model setting, not a guarantee.</p><p>If you miss a date, the topic stays overdue. When you review it, the next date is calculated from that actual session. You can choose your own interval at any time.</p><p><a href="https://digitalcommons.usf.edu/psy_facpub/1766/" target="_blank" rel="noreferrer">Spacing research</a> · <a href="https://github.com/open-spaced-repetition/py-fsrs" target="_blank" rel="noreferrer">About FSRS</a></p></details>
            </div>
            {sessionForm.scheduling_mode === 'manual' && <label>Review again in (days)<input type="number" required min={1} max={3650} value={sessionForm.interval_days} onChange={e => sessionField('interval_days', e.target.value === '' ? '' : Number(e.target.value))} /><small>Your chosen interval will be saved instead of the suggestion.</small></label>}

            <label>Knowledge gaps<textarea rows={3} maxLength={50000} placeholder="What could you not explain or remember?" value={sessionForm.knowledge_gaps} onChange={e => sessionField('knowledge_gaps', e.target.value)} /></label>
            <label>Session notes<textarea rows={2} maxLength={50000} value={sessionForm.notes} onChange={e => sessionField('notes', e.target.value)} /></label>
            <div className="study-actions"><button className="primary" type="submit" disabled={sessionForm.scheduling_mode === 'automatic' && (suggestionLoading || !suggested)}>{busy ? 'Saving…' : editingSessionId ? 'Save changes' : 'Save recall session'}</button>{editingSessionId && <button type="button" onClick={() => { setEditingSessionId(null); setSessionForm(newSession()); }}>Cancel edit</button>}</div>
          </fieldset></form>
        </section>
        <section className="study-panel"><h2>Recall history</h2>{detailLoading ? <p>Loading sessions…</p> : !sessions.length ? <p className="study-empty">Your first session starts the story.</p> : sessions.map(s => <article className="study-session" key={s.id}>
          <div className="study-section-heading"><h3>{displayDate(s.studied_on)} <span className={`study-badge ${s.result}`}>{s.result}</span></h3><span>{s.duration_minutes} min · {s.scheduling_mode === 'automatic' ? 'Suggested interval' : 'Manual interval'} {s.interval_days} day{s.interval_days === 1 ? '' : 's'}</span></div>
          {s.knowledge_gaps && <p className="study-preserve"><strong>Knowledge gaps:</strong> {s.knowledge_gaps}</p>}{s.notes && <p className="study-preserve">{s.notes}</p>}
          <div className="study-actions"><button disabled={busy} onClick={() => { setEditingSessionId(s.id); setSessionForm({ studied_on: s.studied_on, duration_minutes: s.duration_minutes, result: s.result, scheduling_mode: s.scheduling_mode, interval_days: s.interval_days, notes: s.notes, knowledge_gaps: s.knowledge_gaps }); }}>Edit session</button><button className="danger" disabled={busy} onClick={() => askDelete('Delete this session and its attachments? The review schedule will be recalculated.', () => run(async () => { await service.deleteSession(selectedId, s.id); setEditingSessionId(null); setSessionForm(newSession()); setUploadSessionId(''); setTextEditor(null); }, 'Session deleted.'))}>Delete session</button></div>
        </article>)}</section>
      </>}</div>
    </div>}
    {preview && <div className="study-modal" role="dialog" aria-modal="true" aria-label={`Preview ${preview.filename}`}><section className="study-preview"><div className="study-section-heading"><h2>{preview.filename}</h2><button autoFocus onClick={() => setPreview(null)}>Close preview</button></div>{preview.content_type === 'text/plain' ? <pre className="study-text-preview" aria-label="Answer key text">{preview.text}</pre> : preview.content_type === 'application/pdf' ? <iframe title={preview.filename} src={preview.url} /> : <img alt={preview.filename} src={preview.url} />}<button disabled={busy} onClick={() => openFile(preview, false)}>Download original</button></section></div>}
    {confirmation && <div className="study-modal" role="dialog" aria-modal="true" aria-label="Confirm deletion"><section className="study-panel study-confirm"><h2>Confirm deletion</h2><p>{confirmation.message}</p><div className="study-actions"><button autoFocus onClick={() => setConfirmation(null)}>Cancel</button><button className="danger" onClick={() => { const action = confirmation.action; setConfirmation(null); action(); }}>Delete permanently</button></div></section></div>}
  </div>;
}
