/* eslint-disable react-refresh/only-export-components -- route modules intentionally hold lazy components. */
import { lazy } from 'react'
import { createBrowserRouter } from 'react-router-dom'

import { WorkspaceLayout } from './WorkspaceLayout'

const CorrectionPage = lazy(() =>
  import('../pages/CorrectionPage').then(({ CorrectionPage }) => ({
    default: CorrectionPage,
  })),
)
const FinalFoundationPage = lazy(() =>
  import('../pages/FinalFoundationPage').then(({ FinalFoundationPage }) => ({
    default: FinalFoundationPage,
  })),
)
const MultimodalPage = lazy(() =>
  import('../pages/MultimodalPage').then(({ MultimodalPage }) => ({
    default: MultimodalPage,
  })),
)
const OperationsPage = lazy(() =>
  import('../pages/OperationsPage').then(({ OperationsPage }) => ({
    default: OperationsPage,
  })),
)
const ResearchPage = lazy(() =>
  import('../pages/ResearchPage').then(({ ResearchPage }) => ({
    default: ResearchPage,
  })),
)
const UnifiedEvalPage = lazy(() =>
  import('../pages/UnifiedEvalPage').then(({ UnifiedEvalPage }) => ({
    default: UnifiedEvalPage,
  })),
)

export const router = createBrowserRouter([
  {
    element: <WorkspaceLayout />,
    children: [
      {
        path: '/',
        element: <ResearchPage />,
      },
      {
        path: '/research',
        element: <ResearchPage />,
      },
      {
        path: '/tasks/:taskId',
        element: <ResearchPage />,
      },
      {
        path: '/corrections',
        element: <CorrectionPage />,
      },
      {
        path: '/multimodal',
        element: <MultimodalPage />,
      },
      {
        path: '/foundation',
        element: <FinalFoundationPage />,
      },
      {
        path: '/eval',
        element: <UnifiedEvalPage />,
      },
      {
        path: '/operations',
        element: <OperationsPage />,
      },
    ],
  },
])
