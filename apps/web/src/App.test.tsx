import { render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import App from './App'
import { queryClient } from './app/queryClient'

describe('AlphaLens bootstrap application', () => {
  beforeEach(() => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            status: 'ok',
            service: 'api',
            environment: 'test',
          }),
          {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          },
        ),
      ),
    )
  })

  afterEach(() => {
    queryClient.clear()
    vi.unstubAllGlobals()
  })

  it('renders the product boundary and API status', async () => {
    render(<App />)

    expect(
      screen.getByRole('heading', {
        name: /让每一个研究结论/,
      }),
    ).toBeInTheDocument()
    expect(screen.getByText(/当前版本只建立工程骨架/)).toBeInTheDocument()
    expect(await screen.findByText(/API 已连接/)).toBeInTheDocument()
  })
})
