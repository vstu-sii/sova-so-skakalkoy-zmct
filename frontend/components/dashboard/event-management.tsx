'use client'

import { useState, type FormEvent } from 'react'
import { Button } from '@/components/ui/button'
import { getAuthToken } from '@/lib/auth'
import { getEventSubscribers, updateEvent, type EventItem, type SubscriberReport } from '@/lib/api'

export function EventManagement({ event, onRefresh }: { event: EventItem; onRefresh: () => Promise<void> }) {
  const [editing, setEditing] = useState(false)
  const [showReport, setShowReport] = useState(false)
  const [report, setReport] = useState<SubscriberReport | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  async function participants(offset = 0) {
    setShowReport(true)
    setBusy(true)
    setError(null)
    try {
      const token = getAuthToken()
      if (!token) throw new Error('Войдите в кабинет эксперта')
      setReport(await getEventSubscribers(event.id, token, offset))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не удалось загрузить участников')
    } finally { setBusy(false) }
  }

  async function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const form = new FormData(e.currentTarget)
    const priceText = String(form.get('price') || '').trim().replace(',', '.')
    const price = priceText ? Number(priceText) : null
    setError(null)
    if (price !== null && (!Number.isFinite(price) || price < 0)) {
      setError('Цена должна быть неотрицательным числом')
      return
    }
    setBusy(true)
    try {
      const token = getAuthToken()
      if (!token) throw new Error('Войдите в кабинет эксперта')
      await updateEvent(event.id, {
        title: String(form.get('title') || '').trim(),
        date: String(form.get('date') || '').trim() || null,
        location: String(form.get('location') || '').trim() || null,
        description: String(form.get('description') || '').trim() || null,
        price, raw_text: event.raw_text, is_online: form.get('is_online') === 'on',
      }, token)
      setEditing(false)
      setNotice('Изменения сохранены. Уже отправленные посты и письма автоматически не изменяются.')
      try { await onRefresh() } catch { setNotice('Изменения сохранены. Обновите список мероприятий, чтобы увидеть их.') }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не удалось сохранить изменения')
    } finally { setBusy(false) }
  }

  const input = 'w-full rounded-md border bg-background p-2 text-sm'
  return <section className="space-y-3" aria-label={`Управление: ${event.title}`}>
    <div className="flex flex-wrap gap-2">
      <Button variant="outline" size="sm" disabled={busy} aria-expanded={editing}
        onClick={() => { setEditing(!editing); setError(null); setNotice(null) }}>Редактировать</Button>
      <Button variant="outline" size="sm" disabled={busy} aria-expanded={showReport}
        onClick={() => showReport ? setShowReport(false) : participants()}>Участники ({event.subscribers_count})</Button>
    </div>
    {editing && <form onSubmit={save} className="grid gap-3 rounded-lg border p-3">
      <label className="space-y-1">Название<input className={input} name="title" required maxLength={255} defaultValue={event.title} /></label>
      <label className="space-y-1">Дата и время<input className={input} name="date" type="datetime-local" defaultValue={event.date?.slice(0, 16) || ''} /></label>
      <label className="space-y-1">Место<input className={input} name="location" maxLength={500} defaultValue={event.location || ''} /></label>
      <label className="space-y-1">Цена, ₽<input className={input} name="price" type="number" min="0" max="99999999.99" step="0.01" defaultValue={event.price ?? ''} /></label>
      <label className="space-y-1">Описание<textarea className={input} name="description" defaultValue={event.description || ''} /></label>
      <label><input type="checkbox" name="is_online" defaultChecked={event.is_online} /> Онлайн</label>
      <div className="flex gap-2"><Button type="submit" disabled={busy}>{busy ? 'Сохраняем…' : 'Сохранить'}</Button>
        <Button type="button" variant="outline" disabled={busy} onClick={() => setEditing(false)}>Отмена</Button></div>
    </form>}
    {showReport && <div className="overflow-x-auto rounded-lg border p-3">
      <h4 className="font-medium">Записавшиеся участники{report ? ` — ${report.total}` : ''}</h4>
      {busy && <p role="status">Загрузка…</p>}
      {report && <><table className="w-full text-left text-sm"><thead><tr><th className="p-2">Имя</th><th className="p-2">Email</th></tr></thead>
        <tbody>{report.participants.map((p) => <tr key={p.email}><td className="p-2">{p.name || 'Не указано'}</td><td className="p-2">{p.email}</td></tr>)}</tbody></table>
        {report.total === 0 && <p>Пока никто не записался.</p>}
        <div className="flex gap-2 pt-2"><Button size="sm" variant="outline" disabled={busy || report.offset === 0} onClick={() => participants(Math.max(0, report.offset - report.limit))}>Назад</Button>
          <Button size="sm" variant="outline" disabled={busy || report.offset + report.limit >= report.total} onClick={() => participants(report.offset + report.limit)}>Далее</Button>
          <Button size="sm" variant="outline" disabled={busy} onClick={() => participants(report.offset)}>Обновить</Button></div></>}
    </div>}
    {error && <p role="alert" className="text-sm text-destructive">{error}</p>}
    {notice && <p role="status" className="text-sm text-emerald-600">{notice}</p>}
  </section>
}
