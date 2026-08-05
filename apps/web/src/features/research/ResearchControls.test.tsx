import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import type { ComponentProps } from 'react'
import { afterEach, expect, it, vi } from 'vitest'

import {
  DEFAULT_AGENT_FILTERS,
  DEFAULT_AGENT_QUERY,
} from './agentApi'
import {
  type AgentQuerySample,
  ResearchControls,
} from './ResearchControls'

const samples: readonly AgentQuerySample[] = [
  {
    label: 'Sample task',
    query: 'sample query',
    filters: DEFAULT_AGENT_FILTERS,
  },
]

afterEach(cleanup)

it('submits with Enter while preserving Shift+Enter for a newline', () => {
  const onSubmit = vi.fn()
  renderControls({ onSubmit })
  const query = screen.getByLabelText('文档 + 行情联合研究问题')

  fireEvent.keyDown(query, { key: 'Enter', shiftKey: true })
  expect(onSubmit).not.toHaveBeenCalled()

  fireEvent.keyDown(query, { key: 'Enter', shiftKey: false })
  expect(onSubmit).toHaveBeenCalledTimes(1)
})

it('emits one joint structured-filter update and selects complete samples', () => {
  const onChangeFilters = vi.fn()
  const onSelectSample = vi.fn()
  renderControls({ onChangeFilters, onSelectSample })

  fireEvent.change(screen.getByRole('combobox', { name: 'Company' }), {
    target: { value: 'NVDA' },
  })
  expect(onChangeFilters).toHaveBeenLastCalledWith({
    ...DEFAULT_AGENT_FILTERS,
    companyCodes: ['NVDA'],
  })

  fireEvent.click(screen.getByRole('button', { name: '10D' }))
  expect(onChangeFilters).toHaveBeenLastCalledWith({
    ...DEFAULT_AGENT_FILTERS,
    windowSessions: 10,
  })

  fireEvent.click(screen.getByRole('button', { name: 'Sample task' }))
  expect(onSelectSample).toHaveBeenCalledWith(samples[0])
})

function renderControls(
  overrides: Partial<ComponentProps<typeof ResearchControls>> = {},
) {
  return render(
    <ResearchControls
      disabled={false}
      filters={DEFAULT_AGENT_FILTERS}
      onChangeFilters={vi.fn()}
      onChangeQuery={vi.fn()}
      onSelectSample={vi.fn()}
      onSubmit={vi.fn()}
      pending={false}
      query={DEFAULT_AGENT_QUERY}
      samples={samples}
      {...overrides}
    />,
  )
}
