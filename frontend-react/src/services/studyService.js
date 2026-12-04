import api from './api';

export const studyService = {
  topics: () => api.get('/studies/topics').then(r => r.data),
  summary: today => api.get('/studies/summary', { params: { today } }).then(r => r.data),
  createTopic: data => api.post('/studies/topics', data).then(r => r.data),
  updateTopic: (id, data) => api.put(`/studies/topics/${id}`, data).then(r => r.data),
  deleteTopic: id => api.delete(`/studies/topics/${id}`),
  reviewOptions: (id, studiedOn, excludeSessionId) => api.get(`/studies/topics/${id}/review-options`, { params: { studied_on: studiedOn, exclude_session_id: excludeSessionId || undefined } }).then(r => r.data),
  sessions: id => api.get(`/studies/topics/${id}/sessions`).then(r => r.data),
  createSession: (id, data) => api.post(`/studies/topics/${id}/sessions`, data).then(r => r.data),
  updateSession: (id, session, data) => api.put(`/studies/topics/${id}/sessions/${session}`, data).then(r => r.data),
  deleteSession: (id, session) => api.delete(`/studies/topics/${id}/sessions/${session}`),
  attachments: id => api.get(`/studies/topics/${id}/attachments`).then(r => r.data),
  upload: (id, file, sessionId) => {
    const data = new FormData();
    data.append('file', file);
    if (sessionId) data.append('session_id', sessionId);
    return api.post(`/studies/topics/${id}/attachments`, data, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 120000,
    }).then(r => r.data);
  },
  file: (id, preview = false) => api.get(`/studies/attachments/${id}/file`, {
    params: { preview }, responseType: 'blob',
  }).then(r => r.data),
  updateTextAnswer: (id, text) => api.put(`/studies/attachments/${id}/text`, { text }).then(r => r.data),
  deleteAttachment: id => api.delete(`/studies/attachments/${id}`),
};
