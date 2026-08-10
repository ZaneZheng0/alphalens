import { createBrowserRouter } from 'react-router-dom'

import { WorkspaceLayout } from './WorkspaceLayout'
import { CorrectionPage } from '../pages/CorrectionPage'
import { FinalFoundationPage } from '../pages/FinalFoundationPage'
import { MultimodalPage } from '../pages/MultimodalPage'
import { OperationsPage } from '../pages/OperationsPage'
import { ResearchPage } from '../pages/ResearchPage'
import { UnifiedEvalPage } from '../pages/UnifiedEvalPage'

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
