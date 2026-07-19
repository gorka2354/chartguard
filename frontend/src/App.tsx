import { useEffect, useRef, useState } from 'react'

import {
  AccessDenied,
  createChart,
  getPatient,
  listCharts,
  listPatients,
  loginAs,
  resetDemo,
  type Chart,
  type Patient,
  type Role,
  type User,
} from './api'
import { Attachments } from './components/Attachments'
import { AuditPanel } from './components/AuditPanel'

const ROLES: { role: Role; label: string; hint: string }[] = [
  { role: 'admin', label: 'Администратор', hint: 'полный доступ, видит журнал' },
  { role: 'doctor', label: 'Врач Иванов', hint: 'только свои пациенты' },
  { role: 'nurse', label: 'Медсестра', hint: 'чтение, часть полей скрыта' },
  { role: 'patient', label: 'Пациент', hint: 'только своя карта' },
]

function reason(cause: unknown): string {
  return cause instanceof AccessDenied ? cause.reason : String(cause)
}

export function App() {
  const [user, setUser] = useState<User | null>(null)
  const [patients, setPatients] = useState<Patient[]>([])
  const [listError, setListError] = useState<string | null>(null)

  const [selected, setSelected] = useState<Patient | null>(null)
  const [charts, setCharts] = useState<Chart[]>([])
  const [openChart, setOpenChart] = useState<string | null>(null)
  // Ошибка действия показывается рядом с самим действием, а не в общем блоке.
  const [cardError, setCardError] = useState<string | null>(null)

  const [probeId, setProbeId] = useState('')
  const [probeError, setProbeError] = useState<string | null>(null)

  const [auditKey, setAuditKey] = useState(0)
  const refreshAudit = () => setAuditKey((value) => value + 1)

  // Монотонный номер запроса. Быстрое переключение ролей порождает несколько
  // параллельных загрузок; в state попадает только результат самой последней,
  // иначе на экране оказались бы данные одной роли под шапкой другой.
  const requestSeq = useRef(0)

  useEffect(() => {
    void switchRole('doctor')
  }, [])

  async function switchRole(role: Role) {
    const seq = ++requestSeq.current
    setSelected(null)
    setCharts([])
    setOpenChart(null)
    setCardError(null)
    setProbeError(null)
    setListError(null)

    const account = await loginAs(role)
    if (seq !== requestSeq.current) return
    setUser(account)
    try {
      const list = await listPatients()
      if (seq !== requestSeq.current) return
      setPatients(list)
    } catch (cause) {
      if (seq !== requestSeq.current) return
      setPatients([])
      setListError(reason(cause))
    }
    refreshAudit()
  }

  async function openPatient(id: string, fromProbe = false) {
    const seq = ++requestSeq.current
    setCardError(null)
    setProbeError(null)
    try {
      const patient = await getPatient(id)
      const patientCharts = await listCharts(id)
      if (seq !== requestSeq.current) return
      setSelected(patient)
      setCharts(patientCharts)
      setOpenChart(null)
    } catch (cause) {
      if (seq !== requestSeq.current) return
      setSelected(null)
      setCharts([])
      const message = reason(cause)
      if (fromProbe) setProbeError(message)
      else setCardError(message)
    }
    refreshAudit()
  }

  async function addChart() {
    if (!selected) return
    setCardError(null)
    try {
      await createChart(selected.id, 'Контрольный осмотр', 'Состояние без изменений.')
      setCharts(await listCharts(selected.id))
    } catch (cause) {
      setCardError(reason(cause))
    }
    refreshAudit()
  }

  async function reset() {
    setCardError(null)
    try {
      await resetDemo()
      await switchRole(user?.role ?? 'doctor')
    } catch (cause) {
      setCardError(reason(cause))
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
          Роли, права на объекты и поля, файлы через проверку прав, неизменяемый журнал.
          Переключите роль и посмотрите, что изменится.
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
          <button className="link reset" onClick={() => void reset()}>
            сбросить данные
          </button>
        </p>
      )}

      <section className="probe">
        <h2>Прямая ссылка на карту</h2>
        <p className="muted">
          Вставьте идентификатор пациента, который не относится к текущей роли — сервер
          ответит отказом, а не пустой страницей. Попытка попадёт в журнал.
        </p>
        <div className="probe-row">
          <input
            value={probeId}
            onChange={(event) => setProbeId(event.target.value)}
            placeholder="идентификатор пациента"
          />
          <button
            onClick={() => void openPatient(probeId.trim(), true)}
            disabled={!probeId.trim()}
          >
            Открыть
          </button>
        </div>
        {probeError && <p className="denied">Отказано: {probeError}</p>}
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
                    <button
                      className="link"
                      onClick={() => setOpenChart(openChart === chart.id ? null : chart.id)}
                    >
                      {chart.title}
                    </button>
                    <p>{chart.body}</p>
                    {openChart === chart.id && <Attachments chartId={chart.id} />}
                  </li>
                ))}
              </ul>

              <button onClick={() => void addChart()}>Добавить запись</button>
              {cardError && <p className="denied">Отказано: {cardError}</p>}
            </>
          )}
        </section>
      </div>

      {/* Журнал запрашивается только после входа: иначе первый рендер
          уходил бы в 401 и мусорил в консоли. */}
      {user && <AuditPanel refreshKey={auditKey} />}
    </div>
  )
}
