export const runtime = 'nodejs'
export const maxDuration = 150

// A filesystem route bypasses Next's short rewrite proxy timeout for this
// long operation. Other service paths keep their existing rewrites.
export async function POST(request: Request) {
  const publisher = (process.env.PUBLISHER_URL || 'http://vk-publisher:8000').replace(/\/$/, '')
  const controller = new AbortController()
  const timeout = setTimeout(() => controller.abort(), 125000)
  try {
    const authorization = request.headers.get('authorization')
    const result = await fetch(`${publisher}/publish`, {
      method: 'POST', headers: { 'Content-Type': 'application/json', ...(authorization ? { Authorization: authorization } : {}) },
      body: await request.text(), signal: controller.signal, cache: 'no-store',
    })
    return new Response(await result.text(), { status: result.status, headers: {
      'Content-Type': result.headers.get('content-type') || 'application/json', 'Cache-Control': 'no-store',
    } })
  } catch {
    return Response.json({ detail: 'Ответ сервиса публикации не получен. Проверяем статус операции.' }, { status: 502 })
  } finally { clearTimeout(timeout) }
}
