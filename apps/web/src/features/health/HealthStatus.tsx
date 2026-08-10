import { createAlphaLensApiClient } from '@alphalens/api-client'
import { useQuery } from '@tanstack/react-query'

import { useLocale } from '../../app/localeContext'

async function fetchApiHealth() {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const { data, error } = await apiClient.GET('/api/v1/health/live')

  if (error || !data) {
    throw new Error('API health endpoint is unavailable')
  }

  return data
}

export function HealthStatus() {
  const { text } = useLocale()
  const healthQuery = useQuery({
    queryKey: ['api-health'],
    queryFn: fetchApiHealth,
  })

  if (healthQuery.isPending) {
    return (
      <span className="system-status" data-state="checking">
        <span className="status-dot" aria-hidden="true" />
        {text('正在检查 API', 'Checking API')}
      </span>
    )
  }

  if (healthQuery.isError) {
    return (
      <span className="system-status" data-state="offline">
        <span className="status-dot" aria-hidden="true" />
        {text('API 尚未启动', 'API offline')}
      </span>
    )
  }

  return (
    <span className="system-status" data-state="online">
      <span className="status-dot" aria-hidden="true" />
      <span>{text('API 已连接', 'API connected')}</span>
      <span className="system-status__environment">
        · {healthQuery.data.environment}
      </span>
    </span>
  )
}
