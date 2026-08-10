import createClient from 'openapi-fetch'

import type { components, paths } from './schema'

export type AlphaLensApiPaths = paths
export type AlphaLensApiComponents = components

export function createAlphaLensApiClient(baseUrl = '') {
  return createClient<paths>({ baseUrl })
}
