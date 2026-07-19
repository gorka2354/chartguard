export type Role = 'admin' | 'doctor' | 'nurse' | 'patient'

export interface User {
  id: string
  full_name: string
  email: string
  role: Role
}

export interface Patient {
  id: string
  full_name: string
  birth_date: string
  phone: string
  insurance_policy: string
  attending_doctor_id: string
  masked_fields: string[]
}

export interface Chart {
  id: string
  patient_id: string
  author_id: string
  title: string
  body: string
  created_at: string
}

/** Отказ по правам — штатный ответ сервера, а не сбой. */
export class AccessDenied extends Error {
  constructor(public reason: string) {
    super(reason)
  }
}

// В продакшене фронт раздаётся тем же приложением, что и API, поэтому база
// пустая и запросы идут относительными путями. Для локальной разработки
// адрес задаётся в frontend/.env (см. .env.example).
const BASE = import.meta.env.VITE_API_URL ?? ''

let token: string | null = null

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${BASE}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...init.headers,
    },
  })

  if (response.status === 403) {
    const body = await response.json()
    throw new AccessDenied(body.reason ?? 'доступ запрещён')
  }
  if (!response.ok) {
    throw new Error(`${response.status}: ${await response.text()}`)
  }
  if (response.status === 204) {
    return undefined as T
  }
  return response.json() as Promise<T>
}

export async function loginAs(role: Role): Promise<User> {
  const { access_token } = await request<{ access_token: string }>('/auth/demo-login', {
    method: 'POST',
    body: JSON.stringify({ role }),
  })
  token = access_token
  return request<User>('/auth/me')
}

export interface Attachment {
  id: string
  chart_id: string
  filename: string
  content_type: string
  size_bytes: number
  created_at: string
}

export interface DownloadLink {
  url: string
  expires_in_seconds: number
  direct_url: string
}

export interface AuditEvent {
  id: string
  at: string
  actor_id: string | null
  actor_role: Role | null
  action: string
  object_type: string
  object_id: string | null
  outcome: 'allowed' | 'denied'
  reason: string | null
  client_ip: string | null
}

export const listPatients = () => request<Patient[]>('/patients')
export const getPatient = (id: string) => request<Patient>(`/patients/${id}`)
export const listCharts = (id: string) => request<Chart[]>(`/patients/${id}/charts`)

export const createChart = (patientId: string, title: string, body: string) =>
  request<Chart>(`/patients/${patientId}/charts`, {
    method: 'POST',
    body: JSON.stringify({ title, body }),
  })

export const listAttachments = (chartId: string) =>
  request<Attachment[]>(`/charts/${chartId}/attachments`)

export const getDownloadLink = (attachmentId: string) =>
  request<DownloadLink>(`/attachments/${attachmentId}/link`)

export const listAudit = (params: Record<string, string> = {}) =>
  request<AuditEvent[]>(`/audit?${new URLSearchParams({ limit: '25', ...params })}`)

export const resetDemo = () => request<void>('/demo/reset', { method: 'POST' })

/** Загрузка файла идёт multipart, поэтому Content-Type ставит браузер. */
export async function uploadAttachment(chartId: string, file: File): Promise<Attachment> {
  const body = new FormData()
  body.append('file', file)

  const response = await fetch(`${BASE}/charts/${chartId}/attachments`, {
    method: 'POST',
    headers: token ? { Authorization: `Bearer ${token}` } : {},
    body,
  })

  if (response.status === 403) {
    throw new AccessDenied((await response.json()).reason ?? 'доступ запрещён')
  }
  if (!response.ok) {
    throw new Error(`${response.status}: ${await response.text()}`)
  }
  return response.json() as Promise<Attachment>
}
