import { create } from 'zustand'

interface ResearchWorkspaceState {
  selectedCitationId: string | null
  selectCitation: (citationId: string) => void
  resetSelection: () => void
}

export const useResearchWorkspaceStore = create<ResearchWorkspaceState>(
  (set) => ({
    selectedCitationId: null,
    selectCitation: (citationId) => {
      set({ selectedCitationId: citationId })
    },
    resetSelection: () => {
      set({ selectedCitationId: null })
    },
  }),
)
