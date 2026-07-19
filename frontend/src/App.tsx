import { useEffect, useState } from 'react'

import {
  AccessDenied,
  createChart,
  getPatient,
  listCharts,
  listPatients,
  loginAs,
  type Chart,
  type Patient,
  type Role,
  type User,
} from './api'

const ROLES: { role: Role; label: string; hint: string }[] = [
  { role: 'admin', label: 'Администратор', hint: 'полный доступ' },
  { role: 'doctor', label: 'Врач Иванов', hint: 'только свои пациенты' },
  { role: 'nurse', label: 'Медсестра', hint: 'чтение, часть полей скрыта' },
  { role: 'patient', label: 'Пациент', hint: 'только своя карта' },
]

export function App() {
  const [user, setUser] = useState<User | null>(null)
  const [patients, setPatients] = useState<Patient[]>([])
  const [listError, setListError] = useState<string | null>(null)
  const [selected, setSelected] = useState<Patient | null>(null)
  const [charts, setCharts] = useState<Chart[]>([])
  const [probeId, setProbeId] = useState('')
  const [probeResult, setProbeResult] = useState<string | null>(null)

  useEffect(() => {
    void switchRole('doctor')
  }, [])

  async function switchRole(role: Role) {
    setSelected(null)
    setCharts([])
    setProbeResult(null)
    setListError(null)

    const account = await loginAs(role)
    setUser(account)

    try {
      setPatients(await listPatients())
    } catch (error) {
      setPatients([])
      setListError(error instanceof AccessDenied ? error.reason : String(error))
    }
  }

  async function openPatient(id: string) {
    setProbeResult(null)
    try {
      const patient = await getPatient(id)
      setSelected(patient)
      setCharts(await listCharts(id))
    } catch (error) {
      setSelected(null)
      setCharts([])
      setProbeResult(
        error instanceof AccessDenied
          ? `Отказано: ${error.reason}`
          : `Ошибка: ${String(error)}`,
      )
    }
  }

  async function addChart() {
    if (!selected) return
    try {
      await createChart(selected.id, 'Контрольный осмотр', 'Состояние без изменений.')
      setCharts(await listCharts(selected.id))
    } catch (error) {
      setProbeResult(
        error instanceof AccessDenied ? `Отказано: ${error.reason}` : String(error),
      )
    }
  }

  return (
    <div className="page">
      <p className="disclaimer">
        Демонстрационный стенд. Данные сгенерированы скриптом, любые совпадения случайны.
      </p>

      <header>
        <h1>ChartGuard</h1>
        <p className="lead">
          Роли, права на объекты и поля, журнал действий. Переключите роль и посмотрите,
          что изменится.
        </p>
      </header>

      <nav className="roles">
        {ROLES.map(({ role, label, hint }) => (
          <button
            key={role}
            className={user?.role === role ? 'role active' : 'role'}
            onClick={() => void switchRole(role)}
          >
            <strong>{label}</strong>
            <span>{hint}</span>
          </button>
        ))}
      </nav>

      {user && (
        <p className="current">
          Вход выполнен: <strong>{user.full_name}</strong> ({user.role})
        </p>
      )}

      <section className="probe">
        <h2>Прямая ссылка на карту</h2>
        <p className="muted">
          Вставьте идентификатор пациента, который не относится к текущей роли — сервер
          ответит отказом, а не пустой страницей.
        </p>
        <div className="probe-row">
          <input
            value={probeId}
            onChange={(event) => setProbeId(event.target.value)}
            placeholder="идентификатор пациента"
          />
          <button onClick={() => void openPatient(probeId.trim())} disabled={!probeId.trim()}>
            Открыть
          </button>
        </div>
        {probeResult && <p className="denied">{probeResult}</p>}
      </section>

      <div className="columns">
        <section>
          <h2>Пациенты</h2>
          {listError && <p className="denied">Отказано: {listError}</p>}
          {!listError && patients.length === 0 && <p className="muted">Список пуст.</p>}
          <ul className="patients">
            {patients.map((patient) => (
              <li key={patient.id}>
                <button className="link" onClick={() => void openPatient(patient.id)}>
                  {patient.full_name}
                </button>
                <code>{patient.id}</code>
              </li>
            ))}
          </ul>
        </section>

        <section>
          <h2>Карта</h2>
          {!selected && <p className="muted">Выберите пациента.</p>}
          {selected && (
            <>
              <dl className="card">
                <dt>ФИО</dt>
                <dd>{selected.full_name}</dd>
                <dt>Дата рождения</dt>
                <dd>{selected.birth_date}</dd>
                <dt>Телефон</dt>
                <dd className={selected.masked_fields.includes('phone') ? 'masked' : ''}>
                  {selected.phone}
                </dd>
                <dt>Полис</dt>
                <dd
                  className={
                    selected.masked_fields.includes('insurance_policy') ? 'masked' : ''
                  }
                >
                  {selected.insurance_policy}
                </dd>
              </dl>

              {selected.masked_fields.length > 0 && (
                <p className="note">
                  Скрытые поля не приходят с сервера — проверьте вкладку Network.
                </p>
              )}

              <h3>Записи</h3>
              <ul className="charts">
                {charts.map((chart) => (
                  <li key={chart.id}>
                    <strong>{chart.title}</strong>
                    <p>{chart.body}</p>
                  </li>
                ))}
              </ul>

              <button onClick={() => void addChart()}>Добавить запись</button>
            </>
          )}
        </section>
      </div>
    </div>
  )
}
