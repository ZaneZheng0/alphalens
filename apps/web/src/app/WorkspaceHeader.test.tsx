import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, it } from 'vitest'

import { LocaleProvider } from './locale'
import { WorkspaceHeader } from './WorkspaceHeader'

beforeEach(() => {
  window.localStorage.clear()
})

afterEach(() => {
  cleanup()
  window.localStorage.clear()
})

it('switches the primary workspace navigation between Chinese and English', () => {
  render(
    <LocaleProvider>
      <MemoryRouter initialEntries={['/research']}>
        <WorkspaceHeader />
      </MemoryRouter>
    </LocaleProvider>,
  )

  expect(screen.getAllByText('事件研究').length).toBeGreaterThan(0)
  fireEvent.click(screen.getAllByRole('button', { name: 'EN' })[0])
  expect(screen.getAllByText('Event research').length).toBeGreaterThan(0)
  expect(document.documentElement.lang).toBe('en-US')
})
