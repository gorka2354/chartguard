import { useEffect, useRef, useState } from 'react'

import {
  AccessDenied,
  getDownloadLink,
  listAttachments,
  uploadAttachment,
  type Attachment,
  type DownloadLink,
} from '../api'

interface Props {
  chartId: string
}

export function Attachments({ chartId }: Props) {
  const [items, setItems] = useState<Attachment[]>([])
  const [error, setError] = useState<string | null>(null)
  const [link, setLink] = useState<DownloadLink | null>(null)
  const [directResult, setDirectResult] = useState<string | null>(null)
  const fileInput = useRef<HTMLInputElement>(null)

  useEffect(() => {
    // Флаг отмены: если карту переключили до прихода ответа, устаревший
    // список не должен перезаписать список уже открытой карты.
    let cancelled = false
    setLink(null)
    setDirectResult(null)
    setError(null)
    listAttachments(chartId)
      .then((items) => {
        if (!cancelled) setItems(items)
      })
      .catch((cause) => {
        if (!cancelled) handle(cause)
      })
    return () => {
      cancelled = true
    }
  }, [chartId])

  function handle(cause: unknown) {
    setError(cause instanceof AccessDenied ? cause.reason : String(cause))
  }

  async function upload(file: File) {
    setError(null)
    try {
      await uploadAttachment(chartId, file)
      setItems(await listAttachments(chartId))
    } catch (cause) {
      handle(cause)
    }
  }

  async function requestLink(attachmentId: string) {
    setError(null)
    setDirectResult(null)
    try {
      setLink(await getDownloadLink(attachmentId))
    } catch (cause) {
      handle(cause)
    }
  }

  /** Проверка прямого адреса выполняется из браузера — так видно, что
   *  отказ приходит от самого хранилища, а не от нашего бэкенда. */
  async function probeDirect(url: string) {
    try {
      const response = await fetch(url)
      setDirectResult(`Хранилище ответило ${response.status} — файл не отдан`)
    } catch {
      setDirectResult('Хранилище отклонило запрос')
    }
  }

  return (
    <div className="attachments">
      <h3>Вложения</h3>

      {items.length === 0 && <p className="muted">Файлов пока нет.</p>}

      <ul className="files">
        {items.map((item) => (
          <li key={item.id}>
            <span>
              {item.filename} <em>{Math.round(item.size_bytes / 1024) || 1} КБ</em>
            </span>
            <button className="link" onClick={() => void requestLink(item.id)}>
              получить ссылку
            </button>
          </li>
        ))}
      </ul>

      <input
        ref={fileInput}
        type="file"
        onChange={(event) => {
          const file = event.target.files?.[0]
          if (file) void upload(file)
          event.target.value = ''
        }}
      />

      {error && <p className="denied">Отказано: {error}</p>}

      {link && (
        <div className="link-box">
          <p>
            Подписанная ссылка выдана на <strong>{link.expires_in_seconds} секунд</strong>.
          </p>
          <a href={link.url} target="_blank" rel="noreferrer">
            скачать файл
          </a>
          <p className="muted">
            А это прямой адрес объекта в хранилище — он не должен работать:
          </p>
          <code>{link.direct_url}</code>
          <button onClick={() => void probeDirect(link.direct_url)}>
            Проверить прямой адрес
          </button>
          {directResult && <p className="note">{directResult}</p>}
        </div>
      )}
    </div>
  )
}
