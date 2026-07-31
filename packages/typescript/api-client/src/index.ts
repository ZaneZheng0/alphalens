import createClient from 'openapi-fetch'

import type { paths } from './schema'

export type AlphaLensApiPaths = paths

export function createAlphaLensApiClient(baseUrl = '') {
  return createClient<paths>({ baseUrl })
}
