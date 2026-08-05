import { createBrowserRouter } from 'react-router-dom'

import { CorrectionPage } from '../pages/CorrectionPage'
import { MultimodalPage } from '../pages/MultimodalPage'
import { ResearchPage } from '../pages/ResearchPage'

export const router = createBrowserRouter([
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
])
