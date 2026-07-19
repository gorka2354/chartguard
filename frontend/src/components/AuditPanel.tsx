import { useEffect, useState } from 'react'

import { AccessDenied, listAudit, type AuditEvent } from '../api'

interface Props {
  /** Меняется при каждом действии — панель перечитывает журнал. */
  refreshKey: number
}

export function AuditPanel({ refreshKey }: Props) {
  const [events, setEvents] = useState<AuditEvent[]>([])
  const [error, setError] = useState<string | null>(null)
  const [onlyDenied, setOnlyDenied] = useState(false)

  useEffect(() => {
    setError(null)
    listAudit(onlyDenied ? { outcome: 'denied' } : {})
      .then(setEvents)
      .catch((cause) => {
        setEvents([])
        setError(cause instanceof AccessDenied ? cause.reason : String(cause))
      })
  }, [refreshKey, onlyDenied])

  return (
    <section className="audit">
      <h2>Журнал действий</h2>

      {error && (
        <p className="denied">
          Отказано: {error}. Журнал виден только администратору — переключите роль.
        </p>
      )}

      {!error && (
        <>
          <label className="filter">
            <input
              type="checkbox"
              checked={onlyDenied}
              onChange={(event) => setOnlyDenied(event.target.checked)}
            />
            только отказы
          </label>

          <table>
            <thead>
              <tr>
                <th>Время</th>
                <th>Кто</th>
                <th>Действие</th>
                <th>Исход</th>
                <th>Причина</th>
              </tr>
            </thead>
            <tbody>
              {events.map((event) => (
                <tr key={event.id} className={event.outcome === 'denied' ? 'row-denied' : ''}>
                  <td>{new Date(event.at).toLocaleTimeString('ru-RU')}</td>
                  <td>{event.actor_role ?? '—'}</td>
                  <td>
                    <code>{event.action}</code>
                  </td>
                  <td>{event.outcome === 'denied' ? 'отказано' : 'разрешено'}</td>
                  <td className="reason">{event.reason ?? ''}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <p className="note">
            Записи журнала нельзя изменить или удалить: у роли приложения нет прав
            UPDATE и DELETE на эту таблицу.
          </p>
        </>
      )}
    </section>
  )
}
