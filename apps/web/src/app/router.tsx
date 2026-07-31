import { createBrowserRouter } from 'react-router-dom'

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
])
