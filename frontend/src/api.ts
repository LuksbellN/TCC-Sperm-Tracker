/// <reference types="vite/client" />

export const published = import.meta.env.MODE === 'vercel'
const apiBase = published ? '' : (import.meta.env.VITE_API_BASE_URL ?? '').trim().replace(/\/+$/, '')

export const hosted = published || Boolean(apiBase)

export function apiUrl(path: `/api/${string}`) {
  if (published) {
    if (path === '/api/runs') return '/published/catalogue.json.gz'
    const run = /^\/api\/runs\/([\d-]+)(?:\/(playback|events))?$/.exec(path)
    if (run) return `/published/runs/${run[1]}/${run[2] ?? 'detail'}.json.gz`
  }
  return `${apiBase}${path}`
}

export async function getJson<T>(url: string, signal: AbortSignal): Promise<T> {
  const result = await fetch(url, {signal})
  if (!result.ok) {
    const error = await result.json().catch(() => ({}))
    throw new Error(typeof error.detail === 'string' ? error.detail : 'Não foi possível consultar o resultado.')
  }
  if (published && url.endsWith('.json.gz') && result.body) {
    return new Response(result.body.pipeThrough(new DecompressionStream('gzip'), {signal})).json()
  }
  return result.json()
}
