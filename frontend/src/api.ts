/// <reference types="vite/client" />

const apiBase = (import.meta.env.VITE_API_BASE_URL ?? '').trim().replace(/\/+$/, '')

export const hosted = import.meta.env.MODE === 'vercel' || Boolean(apiBase)
export const hasApi = !hosted || Boolean(apiBase)

export function apiUrl(path: `/api/${string}`) {
  return `${apiBase}${path}`
}

export async function getJson<T>(url: string, signal: AbortSignal): Promise<T> {
  const result = await fetch(url, {signal})
  if (!result.ok) {
    const error = await result.json().catch(() => ({}))
    throw new Error(typeof error.detail === 'string' ? error.detail : 'Não foi possível consultar o resultado.')
  }
  return result.json()
}
