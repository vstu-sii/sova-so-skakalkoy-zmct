import { getAuthToken } from '@/lib/auth'
const EXTRACTOR_URL = '/api/extractor'
const COMPOSER_URL = '/api/composer'
const VK_PUBLISHER_URL = '/api/vk-publisher'
const MAILER_URL = '/api/mailer'

export type ExtractResponse = {
  title: string
  date: string | null
  location: string | null
  price: number | null
}

export type ExpertUser = {
  id: string
  email: string
  name: string
  bio?: string | null
  avatar_url?: string | null
  vk_connected?: boolean
  vk_group_id?: string | null
  email_connected?: boolean
  smtp_host?: string | null
  smtp_user?: string | null
}

export type AuthResponse = {
  access_token: string
  token_type: string
  expert: ExpertUser
}

export type PublicationItem = {
  id: string
  channel: string
  status: string
  external_url: string | null
  sent_count: number
  published_at: string | null
}

export type EventItem = {
  id: string
  expert_id: string
  title: string
  description: string | null
  raw_text: string | null
  date: string | null
  location: string | null
  is_online: boolean
  price: number | null
  status: string
  subscribers_count: number
  publications: PublicationItem[]
  created_at: string | null
}

export type EventCreatePayload = {
  title: string
  date: string | null
  location: string | null
  price: number | null
  raw_text?: string | null
  description?: string | null
  is_online?: boolean
}

export type PublicEventApiResponse = {
  id: string
  title: string
  description: string | null
  raw_text: string | null
  date: string | null
  location: string | null
  is_online: boolean
  price: number | null
  status: string
  subscribers_count: number
  expert: {
    name: string
    bio: string | null
    avatar_url: string | null
  }
}

export type SubscribeResponse = {
  status: string
  id: string
  event_id: string
  name: string
  email: string
  message: string
}

export type PublishVkResponse = {
  status: string
  request_id?: string
  persisted?: boolean
  publication_id: string
  event_id: string
  channel: string
  external_url: string | null
  published_at: string | null
  post_text?: string
  message: string
}

export type MailerSendResponse = {
  status: string
  publication_id: string
  event_id: string
  channel: string
  sent_count: number
  recipients: string[]
  published_at: string
  message: string
}

export type PageBlock = {
  type: string
  order: number
  data: Record<string, unknown>
}

export type ComposeResponse = {
  event_id: string
  blocks: PageBlock[]
}

export class ApiError extends Error {
  status: number | null

  constructor(message: string, status: number | null = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

async function request<T>(
  url: string,
  options: { method?: 'GET' | 'POST' | 'PUT' | 'DELETE'; body?: unknown; token?: string | null } = {},
): Promise<T> {
  const { method = 'GET', body, token } = options
  let response: Response
  try {
    response = await fetch(url, {
      method,
      headers: {
        ...(body !== undefined ? { 'Content-Type': 'application/json' } : {}),
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
    })
  } catch {
    throw new ApiError('Сервис недоступен. Проверьте соединение и попробуйте ещё раз.')
  }

  if (!response.ok) {
    let detail = `Ошибка сервера (${response.status})`
    try {
      const data = await response.json()
      if (typeof data?.detail === 'string') {
        detail = data.detail
      } else if (Array.isArray(data?.detail) && data.detail[0]?.msg) {
        detail = String(data.detail[0].msg)
      }
    } catch {
      // тело ответа не JSON — оставляем сообщение по умолчанию
    }
    throw new ApiError(detail, response.status)
  }

  return (await response.json()) as T
}

export function registerExpert(
  name: string,
  email: string,
  password: string,
): Promise<AuthResponse> {
  return request<AuthResponse>(`${EXTRACTOR_URL}/auth/register`, {
    method: 'POST',
    body: { name, email, password },
  })
}

export function loginExpert(email: string, password: string): Promise<AuthResponse> {
  return request<AuthResponse>(`${EXTRACTOR_URL}/auth/login`, {
    method: 'POST',
    body: { email, password },
  })
}

export function fetchCurrentExpert(token: string): Promise<ExpertUser> {
  return request<ExpertUser>(`${EXTRACTOR_URL}/auth/me`, {
    method: 'GET',
    token,
  })
}

export function updateExpertProfile(
  payload: { name: string; bio: string | null; avatar_url: string | null },
  token: string,
): Promise<ExpertUser> {
  return request<ExpertUser>(`${EXTRACTOR_URL}/profile`, {
    method: 'PUT',
    body: payload,
    token,
  })
}

export function connectVkChannel(
  vkGroupId: string,
  vkAccessToken: string,
  token: string,
): Promise<ExpertUser> {
  return request<ExpertUser>(`${EXTRACTOR_URL}/profile/channels/vk`, {
    method: 'PUT',
    body: { vk_group_id: vkGroupId, vk_access_token: vkAccessToken },
    token,
  })
}

export function disconnectVkChannel(token: string): Promise<ExpertUser> {
  return request<ExpertUser>(`${EXTRACTOR_URL}/profile/channels/vk`, {
    method: 'DELETE',
    token,
  })
}

export function connectEmailChannel(
  smtpHost: string,
  smtpUser: string,
  smtpPassword: string,
  token: string,
): Promise<ExpertUser> {
  return request<ExpertUser>(`${EXTRACTOR_URL}/profile/channels/email`, {
    method: 'PUT',
    body: { smtp_host: smtpHost, smtp_user: smtpUser, smtp_password: smtpPassword },
    token,
  })
}

export function disconnectEmailChannel(token: string): Promise<ExpertUser> {
  return request<ExpertUser>(`${EXTRACTOR_URL}/profile/channels/email`, {
    method: 'DELETE',
    token,
  })
}

export function extractAnnouncement(rawText: string, token: string): Promise<ExtractResponse> {
  return request<ExtractResponse>(`${EXTRACTOR_URL}/extract`, {
    method: 'POST',
    body: { raw_text: rawText },
    token,
  })
}

export function createEvent(payload: EventCreatePayload, token: string): Promise<EventItem> {
  return request<EventItem>(`${EXTRACTOR_URL}/events`, {
    method: 'POST',
    body: payload,
    token,
  })
}

export function listMyEvents(token: string): Promise<EventItem[]> {
  return request<EventItem[]>(`${EXTRACTOR_URL}/events`, {
    method: 'GET',
    token,
  })
}

export function updateEvent(eventId: string, payload: EventCreatePayload, token: string): Promise<EventItem> {
  return request<EventItem>(`${EXTRACTOR_URL}/events/${encodeURIComponent(eventId)}`, {
    method: 'PUT', body: payload, token,
  })
}

export type SubscriberReport = {
  event_id: string
  total: number
  offset: number
  limit: number
  participants: { name: string | null; email: string; registered_at: string | null }[]
}

export function getEventSubscribers(eventId: string, token: string, offset = 0): Promise<SubscriberReport> {
  return request<SubscriberReport>(`${EXTRACTOR_URL}/events/${encodeURIComponent(eventId)}/subscribers?offset=${offset}&limit=100`, { token })
}

export function getPublicEventById(eventId: string): Promise<PublicEventApiResponse> {
  return request<PublicEventApiResponse>(`${EXTRACTOR_URL}/events/${encodeURIComponent(eventId)}`, {
    method: 'GET',
  })
}

export function subscribeToEvent(
  eventId: string,
  name: string,
  email: string,
): Promise<SubscribeResponse> {
  return request<SubscribeResponse>(`${EXTRACTOR_URL}/subscribe`, {
    method: 'POST',
    body: { event_id: eventId, name, email },
  })
}

export async function publishEventToVk(eventId: string): Promise<PublishVkResponse> {
  if (!window.confirm('Подтвердить публикацию этого мероприятия в ВК?')) {
    return Promise.reject(new ApiError('Публикация отменена'))
  }
  const storageKey = `vk-pending:${eventId}`
  const operation = window.localStorage.getItem(storageKey) || crypto.randomUUID()
  window.localStorage.setItem(storageKey, operation)
  const token = getAuthToken()
  const deadline = Date.now() + 150000
  function finish(result: PublishVkResponse): PublishVkResponse {
    if (result.persisted !== false) window.localStorage.removeItem(storageKey)
    return result
  }
  try {
    const result = await request<PublishVkResponse>(`${VK_PUBLISHER_URL}/publish`, {
      method: 'POST', body: { event_id: eventId, approved: true, request_id: operation }, token,
    })
    if (result.status === 'published') return finish(result)
  } catch (error) {
    if (error instanceof ApiError && error.status && [400, 401, 403, 404, 422].includes(error.status)) {
      window.localStorage.removeItem(storageKey)
      throw error
    }
    // A proxy error does not prove that the external side effect failed.
    // Reconcile only with GET. Never resend POST automatically.
  }
  while (Date.now() < deadline) {
    await new Promise((resolve) => setTimeout(resolve, 1500))
    try {
      const state = await request<PublishVkResponse>(`${VK_PUBLISHER_URL}/publications/${encodeURIComponent(eventId)}/${operation}`, { token })
      if (state.status === 'published') return finish(state)
      if (state.status === 'failed') {
        window.localStorage.removeItem(storageKey)
        throw new ApiError(state.message, 422)
      }
      if (state.status === 'unknown') throw new ApiError(state.message, 409)
    } catch (error) {
      if (error instanceof ApiError && error.status && [401, 403, 409, 422].includes(error.status)) throw error
      // Processing, transient connection failure or a not-yet-visible operation.
    }
  }
  throw new ApiError('Результат публикации пока не подтверждён. Проверьте стену ВК. Повторный запуск проверит ту же операцию, не создавая новый пост.')
}

export function sendEventMailing(eventId: string): Promise<MailerSendResponse> {
  if (!window.confirm('Подтвердить отправку письма подписчикам этого мероприятия?')) {
    return Promise.reject(new ApiError('Рассылка отменена'))
  }
  return request<MailerSendResponse>(`${MAILER_URL}/send`, {
    method: 'POST',
    body: { event_id: eventId, approved: true },
    token: getAuthToken(),
  })
}

export function composePage(eventId: string): Promise<ComposeResponse> {
  return request<ComposeResponse>(`${COMPOSER_URL}/compose`, {
    method: 'POST',
    body: { event_id: eventId },
  })
}

/** id мероприятия из ?event=... в адресе страницы; "demo" — если не указан. */
export function getCurrentEventId(): string {
  if (typeof window === 'undefined') return 'demo'
  return new URLSearchParams(window.location.search).get('event') || 'demo'
}
