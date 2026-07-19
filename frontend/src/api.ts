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

// 8010, а не привычные 8000: тот порт часто занят другими локальными сервисами.
const BASE = import.meta.env.VITE_API_URL ?? 'http://localhost:8010'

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

export const listPatients = () => request<Patient[]>('/patients')
export const getPatient = (id: string) => request<Patient>(`/patients/${id}`)
export const listCharts = (id: string) => request<Chart[]>(`/patients/${id}/charts`)

export const createChart = (patientId: string, title: string, body: string) =>
  request<Chart>(`/patients/${patientId}/charts`, {
    method: 'POST',
    body: JSON.stringify({ title, body }),
  })
