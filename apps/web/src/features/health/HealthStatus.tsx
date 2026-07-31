import { createAlphaLensApiClient } from '@alphalens/api-client'
import { useQuery } from '@tanstack/react-query'

async function fetchApiHealth() {
  const apiClient = createAlphaLensApiClient(window.location.origin)
  const { data, error } = await apiClient.GET('/api/v1/health/live')

  if (error || !data) {
    throw new Error('API health endpoint is unavailable')
  }

  return data
}

export function HealthStatus() {
  const healthQuery = useQuery({
    queryKey: ['api-health'],
    queryFn: fetchApiHealth,
  })

  if (healthQuery.isPending) {
    return (
      <span className="system-status" data-state="checking">
        <span className="status-dot" aria-hidden="true" />
        正在检查 API
      </span>
    )
  }

  if (healthQuery.isError) {
    return (
      <span className="system-status" data-state="offline">
        <span className="status-dot" aria-hidden="true" />
        API 尚未启动
      </span>
    )
  }

  return (
    <span className="system-status" data-state="online">
      <span className="status-dot" aria-hidden="true" />
      API 已连接 · {healthQuery.data.environment}
    </span>
  )
}
