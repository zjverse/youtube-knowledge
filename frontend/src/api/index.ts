import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  timeout: 600000,
  headers: { 'Content-Type': 'application/json' },
})

export interface VideoTask {
  id: number
  video_id: string
  url: string | null
  title: string | null
  channel: string | null
  upload_date: string | null
  description: string | null
  description_links: string | null
  transcript_path: string | null
  transcript_text: string | null
  markdown_path: string | null
  markdown_content: string | null
  status: string
  progress: number
  progress_stage: string
  estimated_remaining_seconds: number
  elapsed_seconds: number
  error_message: string | null
  input_source: string | null
  created_at: string
  updated_at: string
  started_at: string | null
  completed_at: string | null
}

export interface SubmitRequest {
  urls: string[]
  no_ai: boolean
  force: boolean
  auth_sources: string[]
}

export interface SettingsData {
  OPENAI_API_KEY: string
  OPENAI_BASE_URL: string
  OPENAI_MODEL: string
  YTDLP_COOKIES_FILE: string
  YTDLP_COOKIES_FROM_BROWSER: string
  ENABLE_AUDIO_TRANSCRIPTION: string
  TRANSCRIPTION_PROVIDER: string
  SILICONFLOW_API_KEY: string
  DASHSCOPE_API_KEY: string
  ENABLE_GIT_PUSH: string
  GIT_COMMIT_MESSAGE: string
}

export interface SystemStatus {
  status: string
  database: string
  total_tasks: number
  processing_tasks: number
}

export const tasksApi = {
  submit: (data: SubmitRequest) => api.post('/tasks/submit', data),
  list: () => api.get<{ data: VideoTask[] } | VideoTask[]>('/tasks/list'),
  get: (id: number) => api.get<VideoTask>(`/tasks/${id}`),
  stop: (id: number) => api.post(`/tasks/${id}/stop`),
  regenerate: (id: number) => api.post(`/tasks/${id}/regenerate`),
  updateContent: (id: number, data: { markdown_content: string }) =>
    api.patch(`/tasks/${id}/content`, data),
  delete: (id: number) => api.delete(`/tasks/${id}`),
  getMarkdown: (id: number) => api.get<{ content: string }>(`/tasks/${id}/markdown`),
  getTranscript: (id: number) => api.get<{ content: string }>(`/tasks/${id}/transcript`),
}

export const settingsApi = {
  get: () => api.get<SettingsData>('/settings/'),
  save: (data: SettingsData) => api.post('/settings/', data),
}

export const systemApi = {
  status: () => api.get<SystemStatus>('/system/'),
}

export const STATUS_MAP: Record<string, { color: string; text: string }> = {
  pending: { color: 'default', text: '等待中' },
  processing: { color: 'processing', text: '处理中' },
  done: { color: 'success', text: '已完成' },
  failed: { color: 'error', text: '失败' },
  cancelled: { color: 'warning', text: '已停止' },
}

export default api
