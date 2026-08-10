import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import App from './App'
import { queryClient } from './app/queryClient'
import {
  SUPPORTED_RESEARCH_QUERY,
  type ResearchTaskSnapshot,
} from './features/research/researchApi'
import { useResearchWorkspaceStore } from './features/research/researchStore'

const citation = {
  citationId: 'citation_apple_2024_10k_p22',
  claimId: 'claim_buyback_authorization',
  evidenceId: 'E1',
  documentId: 'document_apple_2024_10k',
  blockId: 'block_document_apple_2024_10k_p0022_b0027',
  pageNumber: 22,
  pageLabel: '19',
  quote:
    'the Company was authorized by the Board to purchase up to $110 billion of the Company’s common stock',
}

const documentParse = {
  documentId: 'document_apple_2024_10k',
  sourceHash:
    'sha256:319e1217afe72f194575e63350ea6c813eaf5caf0c24e59ce8b221fc1b3ea0d4',
  sourceAvailable: true,
  artifactAvailable: true,
  status: 'PARSED',
  parser: {
    name: 'PyMuPDF',
    version: '1.28.0',
    configVersion: 'pymupdf-v1',
    fingerprint:
      'e2898aa120915dfc70605018c2a1f2312ea5a3bfc5ba81e398b06169de57c4e5',
  },
  coordinateSystem: 'normalized_top_left',
  documentIrHash:
    'sha256:27e3d34d154b73ab5e96bc19c35fb43fafceb1e6d3a518453d32469cc4e77d0d',
  pageCount: 121,
  textBlockCount: 2139,
  imageBlockCount: 0,
  lowTextPageCount: 0,
  failedPageCount: 0,
  invalidBboxCount: 0,
  parseQuality: 1,
  semanticAccuracyEvaluated: false,
} as const

const documentChunks = {
  documentId: 'document_apple_2024_10k',
  sourceHash:
    'sha256:319e1217afe72f194575e63350ea6c813eaf5caf0c24e59ce8b221fc1b3ea0d4',
  sourceAvailable: true,
  parseAvailable: true,
  artifactAvailable: true,
  status: 'CHUNKED',
  chunking: {
    configVersion: 'parent-child-v1',
    fingerprint:
      '31e07fd44cc95818b6d90100b3a3a89e20cfbe42f0824de647aa649758a7d7e8',
    strategy: 'structure_aware_parent_child',
    tokenizerName: 'unicode-budget',
    tokenizerVersion: '1.0',
    exactModelTokens: false,
    contextPrefixVersion: 'v1',
  },
  documentIrHash:
    'sha256:27e3d34d154b73ab5e96bc19c35fb43fafceb1e6d3a518453d32469cc4e77d0d',
  chunkSetHash:
    'sha256:bfc5b1219385a701b87dea23fe32328e3e2d4988d869eeba91d1f7268f73511c',
  sourceTextBlockCount: 2139,
  includedTextBlockCount: 2082,
  excludedBoilerplateBlockCount: 57,
  parentCount: 238,
  childCount: 394,
  maximumChildUnits: 698,
  maximumContextualizedChildUnits: 751,
  forcedOverlapChildCount: 0,
  representedSourceCharacterRatio: 1,
} as const

const documentIndex = {
  documentId: 'document_apple_2024_10k',
  sourceHash:
    'sha256:319e1217afe72f194575e63350ea6c813eaf5caf0c24e59ce8b221fc1b3ea0d4',
  sourceAvailable: true,
  parseAvailable: true,
  chunkAvailable: true,
  embeddingAvailable: true,
  engineAvailable: true,
  indexAvailable: true,
  status: 'INDEXED',
  candidateGate: {
    registryVersion: 'embedding-candidates-v1',
    fingerprint:
      '751b9b855746b4e3fe69b61365906875c0e98be088fddf562a5be5ea8db4ee10',
    selectionStatus: 'PENDING_HARD_NEGATIVE_EVAL',
    selectedCandidateId: null,
    goldDatasetAvailable: true,
    goldDatasetStatus: 'FOUNDATION_DEVELOPMENT_ONLY',
    goldDatasetId: 'finance-hard-negative-foundation',
    goldDatasetVersion: 'finance-hard-negative-foundation-v1',
    goldDatasetFingerprint:
      '66bf9b2dbb1a69ca3790501ecfe38dc72c12e4db3471d693e52ab654c8d335e0',
    selectionEligible: false,
    productionCandidateEvaluationCompleted: false,
    candidateModelIds: ['BAAI/bge-m3', 'Qwen/Qwen3-Embedding-0.6B'],
  },
  embedding: {
    configVersion: 'deterministic-fixture-v1',
    fingerprint:
      '902266753f4d3e354fe16631125ba01849ff0a9cd566cbe05ef4806c6d4ef2c1',
    provider: 'deterministic_fixture',
    modelId: 'alphalens/deterministic-fixture-embedding',
    modelRevision: 'sha256-counter-v1',
    dimensions: 1024,
    distanceMetric: 'cosine',
    normalized: true,
    inputField: 'contextualized_content',
    productionModel: false,
    semanticQualityEvaluated: false,
  },
  indexing: {
    configVersion: 'elasticsearch-v1',
    fingerprint:
      'ece4d864403f95eb3a5561c0a70c9546d49b1a714be8f067a662bd6dc14ad5ae',
    engine: 'elasticsearch',
    supportedServerMajor: 8,
    requiredPlugins: ['analysis-smartcn'],
    indexSchemaVersion: 'v001',
    aliasName: 'alphalens_documents_current',
    textAnalyzer: 'smartcn',
    denseVectorDimensions: 1024,
    denseVectorSimilarity: 'cosine',
    hnsw: true,
    retrievalQualityEvaluated: false,
  },
  documentIrHash:
    'sha256:27e3d34d154b73ab5e96bc19c35fb43fafceb1e6d3a518453d32469cc4e77d0d',
  chunkSetHash:
    'sha256:bfc5b1219385a701b87dea23fe32328e3e2d4988d869eeba91d1f7268f73511c',
  embeddingSetHash:
    'sha256:1111111111111111111111111111111111111111111111111111111111111111',
  indexIdentity:
    '2222222222222222222222222222222222222222222222222222222222222222',
  indexName: 'alphalens_documents_v001_222222222222',
  engineVersion: '8.19.0',
  expectedChildCount: 394,
  indexedDocumentCount: 394,
  pluginVerified: true,
  mappingMetaVerified: true,
  documentCountVerified: true,
  completeChunkIdSetVerified: true,
  exactIdSmokeVerified: true,
  aliasTargetVerified: true,
  productionModel: false,
  semanticQualityEvaluated: false,
  retrievalPerformed: false,
  retrievalQualityEvaluated: false,
} as const

const retrievalEvalFoundation = {
  status: 'FOUNDATION_READY',
  dataset: {
    datasetId: 'finance-hard-negative-foundation',
    datasetVersion: 'finance-hard-negative-foundation-v1',
    fingerprint:
      '66bf9b2dbb1a69ca3790501ecfe38dc72c12e4db3471d693e52ab654c8d335e0',
    lifecycle: 'FOUNDATION',
    scope: 'single_public_filing',
    splitPolicy: 'development_only_single_document_fixture',
    caseCount: 20,
    smokeCaseCount: 20,
    hardNegativeCount: 20,
    languageCounts: [
      { label: 'en', count: 16 },
      { label: 'zh-CN', count: 4 },
    ],
    splitCounts: [{ label: 'development', count: 20 }],
    stableEvidenceLabels: true,
    productionCandidateSelectionEligible: false,
  },
  baseline: {
    runId:
      '99d346b5dfd852398ffd9123dbba7224aae1a905e6196ae94aae9a8b4d937b00',
    executedOn: '2026-08-02',
    purpose: 'PIPELINE_SMOKE',
    adapter: 'lexical_bm25',
    configVersion: 'lexical-bm25-smoke-v1',
    configFingerprint:
      '3b61aba17ebb8fa53faaf9f3e8ced9a8341ac8e8cb1b5f08a323a0a669e3e225',
    topK: 10,
    metrics: {
      caseCount: 20,
      recallAt5: 0.75,
      recallAt10: 0.8,
      mrr: 0.561667,
      ndcgAt10: 0.619589,
      hardNegativeCaseCount: 20,
      hardNegativeOutrankRate: 0,
      zeroHitCaseCount: 4,
      failureCaseCount: 5,
    },
    productionRetriever: false,
    semanticModelUsed: false,
    productionCandidateModelsEvaluated: false,
    retrievalQualityClaimable: false,
  },
  languageSlices: [
    {
      language: 'en',
      metrics: {
        caseCount: 16,
        recallAt5: 0.9375,
        recallAt10: 1,
        mrr: 0.702083,
        ndcgAt10: 0.774486,
        hardNegativeCaseCount: 16,
        hardNegativeOutrankRate: 0,
        zeroHitCaseCount: 0,
        failureCaseCount: 1,
      },
    },
    {
      language: 'zh-CN',
      metrics: {
        caseCount: 4,
        recallAt5: 0,
        recallAt10: 0,
        mrr: 0,
        ndcgAt10: 0,
        hardNegativeCaseCount: 4,
        hardNegativeOutrankRate: 0,
        zeroHitCaseCount: 4,
        failureCaseCount: 4,
      },
    },
  ],
  candidateGate: {
    registryVersion: 'embedding-candidates-v1',
    registryFingerprint:
      '751b9b855746b4e3fe69b61365906875c0e98be088fddf562a5be5ea8db4ee10',
    selectionStatus: 'PENDING_HARD_NEGATIVE_EVAL',
    selectedCandidateId: null,
    goldDatasetAvailable: true,
    goldDatasetStatus: 'FOUNDATION_DEVELOPMENT_ONLY',
    selectionEligible: false,
    productionCandidateEvaluationCompleted: false,
    candidateModelIds: ['BAAI/bge-m3', 'Qwen/Qwen3-Embedding-0.6B'],
  },
  limitations: [
    'Only one public company and one annual report are represented.',
    'Lexical BM25 smoke Adapter only; no embedding candidate or reranker was run.',
  ],
} as const

const temporalCorpusFoundation = {
  status: 'TEMPORAL_CORPUS_READY',
  corpus: {
    corpusId: 'temporal_repurchase_foundation',
    corpusVersion: 'temporal_repurchase_foundation_v1',
    fingerprint:
      '2c1fb60e0a775fb205a9a7e1a9af140b45dd13d0ccfbdeed7bc8992bf88a72f4',
    frozenOn: '2026-08-03',
    splitPolicy: 'company_event_chain_isolated_v1',
    companyCount: 2,
    documentCount: 10,
    eventCount: 2,
    relationCount: 8,
    developmentDocumentCount: 6,
    heldOutDocumentCount: 4,
  },
  pipeline: {
    reportId: 'temporal_repurchase_foundation_batch',
    reportVersion: 'temporal_repurchase_foundation_batch_v1',
    fingerprint:
      'bc9f07c66edf15a3c350d02e25ee42b1c3cb5dae5e79b531455cfdea28d8007f',
    verifiedOn: '2026-08-03',
    parserConfigVersion: 'pymupdf-v1',
    parserFingerprint:
      'e2898aa120915dfc70605018c2a1f2312ea5a3bfc5ba81e398b06169de57c4e5',
    chunkConfigVersion: 'parent-child-filings-v2',
    chunkConfigFingerprint:
      '6f6a565d1d9685f2f33b2b7bb5c8177ea0b20a542b20105ad0aed0e35bed871e',
    sourceArtifactsVerified: true,
    documentIrArtifactsVerified: true,
    chunkSetArtifactsVerified: true,
    relationEvidenceBlocksVerified: true,
  },
  dataset: {
    datasetId: 'temporal_repurchase_heldout_foundation',
    datasetVersion: 'temporal_repurchase_heldout_foundation_v1',
    fingerprint:
      '3a63732407b1dac30cd16cb4b6a71af2e00dbe6e3b4823570c25b2046487421d',
    scope: 'multi_document_temporal_corpus',
    splitPolicy: 'company_event_chain_isolated_v1',
    sourceDocumentCount: 10,
    caseCount: 16,
    evidenceCount: 21,
    hardNegativeCount: 16,
    developmentCaseCount: 8,
    heldOutCaseCount: 8,
    languageCounts: [
      { label: 'en', count: 12 },
      { label: 'zh-CN', count: 4 },
    ],
    stableEvidenceLabels: true,
    productionCandidateSelectionEligible: false,
  },
  timelines: [
    {
      companyCode: 'AAPL',
      companyName: 'Apple Inc.',
      split: 'development',
      documents: [
        {
          documentId: 'document_apple_2023_10k',
          title: 'Apple Inc. 2023 Form 10-K',
          documentType: '10-K',
          reportPeriod: '2023-FY',
          publishedDate: '2023-11-03',
          split: 'development',
          sourceHash: `sha256:${'1'.repeat(64)}`,
          sourceArtifactStatus: 'ALREADY_PRESENT',
          parseArtifactStatus: 'ALREADY_PRESENT',
          parseStatus: 'PARSED',
          chunkArtifactStatus: 'ALREADY_PRESENT',
          pageCount: 80,
          textBlockCount: 1761,
          parentCount: 198,
          childCount: 288,
          relationEvidenceBlockIds: [],
        },
        {
          documentId: 'document_apple_2024_10k',
          title: 'Apple Inc. 2024 Form 10-K',
          documentType: '10-K',
          reportPeriod: '2024-FY',
          publishedDate: '2024-11-01',
          split: 'development',
          sourceHash: `sha256:${'2'.repeat(64)}`,
          sourceArtifactStatus: 'ALREADY_PRESENT',
          parseArtifactStatus: 'ALREADY_PRESENT',
          parseStatus: 'PARSED',
          chunkArtifactStatus: 'ALREADY_PRESENT',
          pageCount: 121,
          textBlockCount: 2139,
          parentCount: 238,
          childCount: 394,
          relationEvidenceBlockIds: [
            'block_document_apple_2024_10k_p0022_b0027',
          ],
        },
      ],
      events: [
        {
          eventId: 'event_aapl_share_repurchase_progression',
          eventType: 'share_repurchase',
          eventDate: '2023-11-03',
          status: 'IN_PROGRESS',
          title: 'Apple filing-reported share repurchase program progression',
          documentIds: [
            'document_apple_2023_10k',
            'document_apple_2024_10k',
          ],
        },
      ],
      relations: [
        {
          relationId: 'relation_aapl_progress',
          eventId: 'event_aapl_share_repurchase_progression',
          relationType: 'PROGRESSES',
          sourceDocumentId: 'document_apple_2024_10k',
          targetDocumentId: 'document_apple_2023_10k',
          effectiveAt: '2024-11-01T00:00:00Z',
          evidenceBlockId:
            'block_document_apple_2024_10k_p0022_b0027',
          rationale: 'Later filing reports the newer state.',
        },
      ],
    },
    {
      companyCode: 'NVDA',
      companyName: 'NVIDIA Corporation',
      split: 'held_out',
      documents: [
        {
          documentId: 'document_nvidia_fy2025_q1_10q',
          title: 'NVIDIA Corporation FY2025 Q1 Form 10-Q',
          documentType: '10-Q',
          reportPeriod: 'FY2025-Q1',
          publishedDate: '2024-05-29',
          split: 'held_out',
          sourceHash: `sha256:${'3'.repeat(64)}`,
          sourceArtifactStatus: 'ALREADY_PRESENT',
          parseArtifactStatus: 'ALREADY_PRESENT',
          parseStatus: 'PARSED',
          chunkArtifactStatus: 'ALREADY_PRESENT',
          pageCount: 126,
          textBlockCount: 1647,
          parentCount: 188,
          childCount: 377,
          relationEvidenceBlockIds: [],
        },
        {
          documentId: 'document_nvidia_fy2025_q2_10q',
          title: 'NVIDIA Corporation FY2025 Q2 Form 10-Q',
          documentType: '10-Q',
          reportPeriod: 'FY2025-Q2',
          publishedDate: '2024-08-28',
          split: 'held_out',
          sourceHash: `sha256:${'4'.repeat(64)}`,
          sourceArtifactStatus: 'ALREADY_PRESENT',
          parseArtifactStatus: 'ALREADY_PRESENT',
          parseStatus: 'PARSED',
          chunkArtifactStatus: 'ALREADY_PRESENT',
          pageCount: 80,
          textBlockCount: 1135,
          parentCount: 130,
          childCount: 270,
          relationEvidenceBlockIds: [
            'block_document_nvidia_fy2025_q2_10q_p0020_b0009',
          ],
        },
      ],
      events: [
        {
          eventId: 'event_nvda_share_repurchase_progression',
          eventType: 'share_repurchase',
          eventDate: '2024-05-29',
          status: 'IN_PROGRESS',
          title:
            'NVIDIA filing-reported share repurchase program progression',
          documentIds: [
            'document_nvidia_fy2025_q1_10q',
            'document_nvidia_fy2025_q2_10q',
          ],
        },
      ],
      relations: [
        {
          relationId: 'relation_nvda_progress',
          eventId: 'event_nvda_share_repurchase_progression',
          relationType: 'PROGRESSES',
          sourceDocumentId: 'document_nvidia_fy2025_q2_10q',
          targetDocumentId: 'document_nvidia_fy2025_q1_10q',
          effectiveAt: '2024-08-28T00:00:00Z',
          evidenceBlockId:
            'block_document_nvidia_fy2025_q2_10q_p0020_b0009',
          rationale: 'Later filing reports the newer state.',
        },
      ],
    },
  ],
  capabilityBoundary: {
    temporalCorpusReady: true,
    temporalRagAvailable: false,
    productRetrievalAvailable: false,
    productionEmbeddingSelected: false,
    answerGenerationAvailable: false,
    modelSelectionStatus: 'MODEL_SELECTION_NOT_RUN',
    adversarialSplitStatus: 'ADVERSARIAL_SPLIT_DEFERRED',
  },
  limitations: [
    'Two companies and two event chains only.',
    'No production model has been selected.',
  ],
} as const

const embeddingSelectionFoundation = {
  status: 'EMBEDDING_SELECTION_RECORDED',
  artifact: {
    reportId: 'embedding_model_selection_foundation',
    reportVersion: 'embedding_model_selection_foundation_v1',
    runId:
      '3b817b3ed195c135b1ed54ee6f48499518dcafe5e14abdc148b4bcb35a853f23',
    reportFingerprint:
      '42a1b87ea10be603511215d5babfc18a61effcdb2239a37ffb011af70e724fe6',
    executedOn: '2026-08-03',
    experimentCommit: '391236f3a6de19a1f118e7258745bd0471723a85',
    configVersion: 'embedding-model-selection-onnx-int8-v1',
    configFingerprint:
      'bf96c431ddfd15b9feb0f5ed78b63595db66c4f28cf5248ae205b688123986bc',
    lexicalReferenceRunId:
      '5936cfcf2badb5e9561a75f38b014b9027dc90a31306dc9cd81602602e96129b',
  },
  source: {
    corpusId: 'temporal_repurchase_foundation',
    corpusVersion: 'temporal_repurchase_foundation_v1',
    corpusFingerprint:
      '2c1fb60e0a775fb205a9a7e1a9af140b45dd13d0ccfbdeed7bc8992bf88a72f4',
    datasetId: 'temporal_repurchase_heldout_foundation',
    datasetVersion: 'temporal_repurchase_heldout_foundation_v1',
    datasetFingerprint:
      '3a63732407b1dac30cd16cb4b6a71af2e00dbe6e3b4823570c25b2046487421d',
    splitPolicy: 'company_event_chain_isolated_v1',
    documentCount: 10,
    childCount: 2610,
    caseCount: 16,
    developmentCaseCount: 8,
    heldOutCaseCount: 8,
  },
  runtimeProfile: {
    backend: 'onnxruntime',
    executionProvider: 'CPUExecutionProvider',
    quantization: 'dynamic_qint8',
    targetIsaProfile: 'avx2',
    dimensions: 1024,
    maximumInputTokens: 1024,
    batchSize: 4,
    topK: 10,
    normalized: true,
  },
  lexicalReference: {
    runId:
      '5936cfcf2badb5e9561a75f38b014b9027dc90a31306dc9cd81602602e96129b',
    adapter: 'lexical_bm25',
    metrics: {
      caseCount: 16,
      recallAt5: 0.625,
      recallAt10: 0.71875,
      mrr: 0.396875,
      ndcgAt10: 0.459543,
      hardNegativeCaseCount: 16,
      hardNegativeOutrankRate: 0,
      zeroHitCaseCount: 4,
      failureCaseCount: 7,
    },
    productionRetriever: false,
    semanticModelUsed: false,
    candidateGateParticipant: false,
  },
  candidates: [
    {
      candidateId: 'bge-m3',
      modelId: 'BAAI/bge-m3',
      modelRevision: '5617a9f61b028005a4858fdac845db406aefb181',
      tokenizerRevision:
        '5617a9f61b028005a4858fdac845db406aefb181',
      candidateConfigFingerprint:
        '99d0ad2c21f351c0f95cd76abba0b99afe83608a2089030f1b575fc2ecdef585',
      runtimeFingerprint:
        '600c10878d4f7c4af7f01b7e93dea25d17f28658ed16f5e080c51f1fed88f336',
      pooling: 'sentence_embedding',
      queryInstructionApplied: false,
      runtimeIdentityVerified: true,
      development: {
        caseCount: 8,
        recallAt5: 0.75,
        recallAt10: 0.9375,
        mrr: 0.590774,
        ndcgAt10: 0.671377,
        hardNegativeCaseCount: 8,
        hardNegativeOutrankRate: 0,
        zeroHitCaseCount: 0,
        failureCaseCount: 3,
      },
      heldOut: {
        caseCount: 8,
        recallAt5: 0.5,
        recallAt10: 0.625,
        mrr: 0.179167,
        ndcgAt10: 0.281817,
        hardNegativeCaseCount: 8,
        hardNegativeOutrankRate: 0,
        zeroHitCaseCount: 3,
        failureCaseCount: 4,
      },
      heldOutChineseRecallAt10: 1,
      gateStatus: 'FAILED',
      gatePassed: false,
      gateFailureReasons: [
        'HELD_OUT_RECALL_AT_10_BELOW_MINIMUM',
        'HELD_OUT_ZERO_HIT_CASES_ABOVE_MAXIMUM',
      ],
      selectedForIndexing: false,
      observation: {
        documentCount: 10,
        childCount: 2610,
        maximumDocumentTokens: 727,
        maximumQueryTokens: 41,
        truncatedInputCount: 0,
        embeddingSeconds: 1604.092655,
        queryEmbeddingSeconds: 0.744408,
        retrievalSeconds: 0.134078,
        contextsPerSecond: 1.627088,
        cacheCreatedDocumentCount: 10,
        cacheReusedDocumentCount: 0,
      },
    },
    {
      candidateId: 'qwen3-embedding-0.6b',
      modelId: 'Qwen/Qwen3-Embedding-0.6B',
      modelRevision: '97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3',
      tokenizerRevision:
        '97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3',
      candidateConfigFingerprint:
        'ca130e6aaaef0a573f0195fbc4cbb0ef873dffe7153fc5ea768fa8edea8517a9',
      runtimeFingerprint:
        'cc00e3edc93849cde26ca89cab39dea0166b1ef1a18eafdb28cb79d4ad501d67',
      pooling: 'last_token',
      queryInstructionApplied: true,
      runtimeIdentityVerified: true,
      development: {
        caseCount: 8,
        recallAt5: 0.6875,
        recallAt10: 0.75,
        mrr: 0.427083,
        ndcgAt10: 0.476574,
        hardNegativeCaseCount: 8,
        hardNegativeOutrankRate: 0.125,
        zeroHitCaseCount: 2,
        failureCaseCount: 4,
      },
      heldOut: {
        caseCount: 8,
        recallAt5: 0.875,
        recallAt10: 0.875,
        mrr: 0.625,
        ndcgAt10: 0.677109,
        hardNegativeCaseCount: 8,
        hardNegativeOutrankRate: 0.125,
        zeroHitCaseCount: 1,
        failureCaseCount: 2,
      },
      heldOutChineseRecallAt10: 0.5,
      gateStatus: 'PASSED',
      gatePassed: true,
      gateFailureReasons: [],
      selectedForIndexing: true,
      observation: {
        documentCount: 10,
        childCount: 2610,
        maximumDocumentTokens: 958,
        maximumQueryTokens: 67,
        truncatedInputCount: 0,
        embeddingSeconds: 3076.980904,
        queryEmbeddingSeconds: 1.965702,
        retrievalSeconds: 0.123986,
        contextsPerSecond: 0.848234,
        cacheCreatedDocumentCount: 10,
        cacheReusedDocumentCount: 0,
      },
    },
  ],
  selectionPolicy: {
    primaryMetric: 'held_out_recall_at_10',
    tieBreakers: [
      'held_out_ndcg_at_10',
      'held_out_mrr',
      'held_out_recall_at_5',
      'held_out_hard_negative_outrank_rate_ascending',
    ],
    minimumHeldOutRecallAt10: 0.75,
    maximumHeldOutZeroHitCaseCount: 2,
    maximumHeldOutHardNegativeOutrankRate: 0.5,
    minimumHeldOutZhRecallAt10: 0.5,
    exactTieResult: 'TIED_NO_SELECTION',
  },
  decision: {
    status: 'FOUNDATION_SELECTED_FOR_INDEXING',
    selectedCandidateId: 'qwen3-embedding-0.6b',
    passingCandidateIds: ['qwen3-embedding-0.6b'],
    productionApproved: false,
    retrievalQualityClaimable: false,
    rationale:
      'The selected foundation candidate passed every held-out gate.',
  },
  capabilityBoundary: {
    foundationModelSelectionCompleted: true,
    foundationIndexingCandidateSelected: true,
    productionApproved: false,
    retrievalQualityClaimable: false,
    finalTestAvailable: false,
    adversarialSplitAvailable: false,
    productRetrievalAvailable: false,
    rerankerEvaluated: false,
    onlineLatencyMeasured: false,
    runtimeObservationScope: 'single_local_cpu_cache_build',
  },
  limitations: [
    'One company-held-out selection observation; no unbiased final test.',
  ],
} as const

const indexFoundation = {
  status: 'FOUNDATION_INDEX_PUBLISHED',
  artifact: {
    embeddingManifestVersion: 'qwen_embedding_corpus_foundation_v1',
    embeddingManifestFingerprint:
      '82c1edabf78dd508bc977ee7629423214e4c51112e7acc626b89ffeb5478393b',
    embeddingManifestGeneratedOn: '2026-08-03',
    indexReportVersion: 'qwen_corpus_index_foundation_v1',
    indexReportFingerprint:
      '03fc8ac3955d4ccf6f3cd7d19728c3379a7a5970e2f4055e21db20a88a608cc4',
    indexPublishedOn: '2026-08-03',
  },
  model: {
    candidateId: 'qwen3-embedding-0.6b',
    modelId: 'Qwen/Qwen3-Embedding-0.6B',
    modelRevision: '97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3',
    tokenizerRevision:
      '97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3',
    runtimeFingerprint:
      'cc00e3edc93849cde26ca89cab39dea0166b1ef1a18eafdb28cb79d4ad501d67',
    provider: 'onnxruntime',
    executionProvider: 'CPUExecutionProvider',
    quantization: 'dynamic_qint8',
    pooling: 'last_token',
    dimensions: 1024,
    normalized: true,
    selectedForIndexing: true,
  },
  source: {
    corpusId: 'temporal_repurchase_foundation',
    corpusVersion: 'temporal_repurchase_foundation_v1',
    corpusFingerprint:
      '2c1fb60e0a775fb205a9a7e1a9af140b45dd13d0ccfbdeed7bc8992bf88a72f4',
    companyCount: 2,
    sourceDocumentCount: 10,
    indexedChildCount: 2610,
    developmentDocumentCount: 6,
    heldOutDocumentCount: 4,
  },
  runtime: {
    engine: 'elasticsearch',
    engineVersion: '8.19.0',
    indexName: 'alphalens_filings_v002_ca866c030b4e',
    aliasName: 'alphalens_filings_foundation_current',
    indexIdentity:
      'ca866c030b4ea595b1e09537f6d3ad47d8f76183123ee6ddf0d03be81d738a37',
    analyzer: 'smartcn',
    similarity: 'cosine',
    vectorDimensions: 1024,
    hnswM: 16,
    hnswEfConstruction: 100,
    requiredPlugins: ['analysis-smartcn'],
  },
  verification: {
    runtimePluginVerified: true,
    reportMappingMetaVerified: true,
    reportDocumentCountVerified: true,
    reportCompleteChunkIdSetVerified: true,
    reportExactIdSmokeVerified: true,
    liveMappingMetaVerified: true,
    liveDocumentCountVerified: true,
    liveAliasTargetVerified: true,
  },
  capabilityBoundary: {
    selectedModelIndexed: true,
    productRetrievalAvailable: false,
    hybridRetrievalAvailable: false,
    rrfAvailable: false,
    rerankerEvaluated: false,
    productionApproved: false,
    retrievalQualityClaimable: false,
    answerGenerationAvailable: false,
  },
  limitations: [
    'The selected Qwen vectors are indexed, but no product query API or Hybrid Retrieval path is enabled in M9.',
  ],
} as const

const hybridMetric = {
  caseCount: 8,
  recallAt5: 0.75,
  recallAt10: 0.875,
  mrr: 0.703125,
  ndcgAt10: 0.695469,
  hardNegativeCaseCount: 8,
  hardNegativeOutrankRate: 0.25,
  zeroHitCaseCount: 1,
  failureCaseCount: 3,
} as const

const hybridRetrievalFoundation = {
  status: 'HYBRID_RETRIEVAL_EVALUATED',
  artifact: {
    reportVersion: 'hybrid_retrieval_foundation_v1',
    reportFingerprint:
      '19dfa4863fbd27e44429f3fe7c0c39df800cb684c0ea338befb1486339df759f',
    runId:
      '17865974c0a3f0176eef3ccdc9d190630a671efde4f06a10f776dc4e743382e2',
    executedOn: '2026-08-03',
    experimentCommit: '74d0c705db1e8c16909a0c96059e81798eba5b81',
    configVersion: 'hybrid-retrieval-foundation-v1',
    configFingerprint:
      '7ca82b05dadfdcd7858f2d71c89157c8882e18a92986af68ed39ab7ac977751d',
  },
  source: {
    datasetId: 'temporal_repurchase_heldout_foundation',
    datasetVersion: 'temporal_repurchase_heldout_foundation_v1',
    datasetFingerprint:
      '3a63732407b1dac30cd16cb4b6a71af2e00dbe6e3b4823570c25b2046487421d',
    corpusId: 'temporal_repurchase_foundation',
    corpusVersion: 'temporal_repurchase_foundation_v1',
    corpusFingerprint:
      '2c1fb60e0a775fb205a9a7e1a9af140b45dd13d0ccfbdeed7bc8992bf88a72f4',
    splitPolicy: 'company_event_chain_isolated_v1',
    sourceDocumentCount: 10,
    indexedChildCount: 2610,
    caseCount: 16,
    developmentCaseCount: 8,
    heldOutCaseCount: 8,
    indexName: 'alphalens_filings_v002_ca866c030b4e',
    aliasName: 'alphalens_filings_foundation_current',
    indexIdentity:
      'ca866c030b4ea595b1e09537f6d3ad47d8f76183123ee6ddf0d03be81d738a37',
  },
  parameters: {
    bm25Fields: ['contextualized_content^2', 'content'],
    bm25TopK: 30,
    denseTopK: 30,
    denseNumCandidates: 100,
    denseDimensions: 1024,
    rrfRankConstant: 60,
    rrfBm25Weight: 1,
    rrfDenseWeight: 1,
    rrfTopK: 30,
    metadataFilterFields: [
      'company_code',
      'document_id',
      'document_type',
      'published_date',
    ],
  },
  strategies: [
    {
      strategy: 'bm25',
      development: {
        ...hybridMetric,
        recallAt10: 0.75,
        mrr: 0.54375,
      },
      heldOut: {
        ...hybridMetric,
        recallAt5: 0.6875,
        recallAt10: 0.75,
        mrr: 0.458333,
        ndcgAt10: 0.470754,
        hardNegativeOutrankRate: 0.375,
        zeroHitCaseCount: 2,
        failureCaseCount: 5,
      },
      heldOutChineseRecallAt10: 0.5,
    },
    {
      strategy: 'dense',
      development: {
        ...hybridMetric,
        recallAt10: 0.75,
        mrr: 0.46875,
      },
      heldOut: {
        ...hybridMetric,
        mrr: 0.437829,
        ndcgAt10: 0.54826,
        hardNegativeOutrankRate: 0.375,
        zeroHitCaseCount: 0,
        failureCaseCount: 4,
      },
      heldOutChineseRecallAt10: 0.5,
    },
    {
      strategy: 'rrf',
      development: {
        ...hybridMetric,
        recallAt10: 0.875,
        mrr: 0.422078,
      },
      heldOut: hybridMetric,
      heldOutChineseRecallAt10: 0.5,
    },
  ],
  gate: {
    passed: true,
    betterSingleLane: 'dense',
    betterSingleLaneRecallAt10: 0.875,
    rrfHeldOutChineseRecallAt10: 0.5,
    failureReasons: [],
  },
  decision: {
    status: 'RRF_FOUNDATION_ACCEPTED_FOR_NEXT_STAGE',
    recommendedStrategy: 'rrf',
    rerankerNext: true,
    rationale: ['RRF passed every pre-registered M10 held-out gate.'],
  },
  observation: {
    maximumQueryTokens: 67,
    truncatedQueryCount: 0,
    totalQueryEmbeddingSeconds: 2.7,
    totalBm25WallSeconds: 3.6,
    totalDenseWallSeconds: 1.5,
    totalFusionSeconds: 0.07,
  },
  cases: [
    {
      caseId: 'aapl_2024_authorization_state',
      question: 'What share repurchase authorization did Apple disclose?',
      language: 'en',
      queryType: 'amount',
      split: 'development',
      companyCode: 'AAPL',
      rrfFirstRelevantRank: 3,
      rrfFirstHardNegativeRank: 8,
      rrfFailureCodes: [],
    },
    {
      caseId: 'nvda_2025_q2_repurchase_state',
      question:
        'What share repurchase authorization remained available to NVIDIA?',
      language: 'en',
      queryType: 'amount',
      split: 'held_out',
      companyCode: 'NVDA',
      rrfFirstRelevantRank: 1,
      rrfFirstHardNegativeRank: 9,
      rrfFailureCodes: [],
    },
  ],
  capabilityBoundary: {
    realIndexRetrievalEvaluated: true,
    hybridRetrievalEvaluated: true,
    rrfEvaluated: true,
    debugReplayAvailable: true,
    liveQueryApiAvailable: false,
    productRetrievalAvailable: false,
    answerPathEnabled: false,
    rerankerEvaluated: false,
    productionApproved: false,
    retrievalQualityClaimable: false,
  },
  limitations: [
    'One company-held-out foundation observation; no final test.',
  ],
} as const

const retrievalDebugCase = {
  status: 'FROZEN_RETRIEVAL_REPLAY',
  reportRunId:
    '17865974c0a3f0176eef3ccdc9d190630a671efde4f06a10f776dc4e743382e2',
  reportFingerprint:
    '19dfa4863fbd27e44429f3fe7c0c39df800cb684c0ea338befb1486339df759f',
  indexAlias: 'alphalens_filings_foundation_current',
  query: {
    caseId: 'nvda_2025_q2_repurchase_state',
    rawQuery:
      'What share repurchase authorization remained available to NVIDIA?',
    normalizedQuery:
      'What share repurchase authorization remained available to NVIDIA?',
    language: 'en',
    queryType: 'amount',
    companyCodes: ['NVDA'],
    documentIds: [],
    documentTypes: [],
    publishedFrom: null,
    publishedTo: null,
    route: 'hybrid_retrieval_foundation',
  },
  queryTokenCount: 23,
  timing: {
    queryEmbeddingMilliseconds: 158.3,
    bm25WallMilliseconds: 94.2,
    bm25EngineMilliseconds: 8,
    denseWallMilliseconds: 61.4,
    denseEngineMilliseconds: 5,
    fusionMilliseconds: 1.2,
  },
  lanes: [
    {
      strategy: 'bm25',
      metrics: { ...hybridMetric, caseCount: 1 },
      results: [
        {
          rank: 1,
          score: 12.3456,
          chunkId: `chunk_${'1'.repeat(32)}`,
          parentChunkId: `parent_${'2'.repeat(32)}`,
          documentId: 'document_nvidia_fy2025_q2_10q',
          companyCode: 'NVDA',
          pageNumber: 30,
          sectionPath: ['Share repurchase'],
          contentExcerpt:
            'NVIDIA disclosed the remaining authorization under its repurchase program.',
          sourceSpans: [
            {
              blockId:
                'block_document_nvidia_fy2025_q2_10q_p0030_b0001',
              pageIndex: 29,
              pageNumber: 30,
              startChar: 0,
              endChar: 80,
            },
          ],
          contributions: [],
        },
      ],
    },
    {
      strategy: 'dense',
      metrics: { ...hybridMetric, caseCount: 1 },
      results: [
        {
          rank: 1,
          score: 0.8214,
          chunkId: `chunk_${'1'.repeat(32)}`,
          parentChunkId: `parent_${'2'.repeat(32)}`,
          documentId: 'document_nvidia_fy2025_q2_10q',
          companyCode: 'NVDA',
          pageNumber: 30,
          sectionPath: ['Share repurchase'],
          contentExcerpt:
            'NVIDIA disclosed the remaining authorization under its repurchase program.',
          sourceSpans: [
            {
              blockId:
                'block_document_nvidia_fy2025_q2_10q_p0030_b0001',
              pageIndex: 29,
              pageNumber: 30,
              startChar: 0,
              endChar: 80,
            },
          ],
          contributions: [],
        },
      ],
    },
    {
      strategy: 'rrf',
      metrics: { ...hybridMetric, caseCount: 1 },
      results: [
        {
          rank: 1,
          score: 0.032786,
          chunkId: `chunk_${'1'.repeat(32)}`,
          parentChunkId: `parent_${'2'.repeat(32)}`,
          documentId: 'document_nvidia_fy2025_q2_10q',
          companyCode: 'NVDA',
          pageNumber: 30,
          sectionPath: ['Share repurchase'],
          contentExcerpt:
            'NVIDIA disclosed the remaining authorization under its repurchase program.',
          sourceSpans: [
            {
              blockId:
                'block_document_nvidia_fy2025_q2_10q_p0030_b0001',
              pageIndex: 29,
              pageNumber: 30,
              startChar: 0,
              endChar: 80,
            },
          ],
          contributions: [
            {
              source: 'bm25',
              sourceRank: 1,
              sourceScore: 12.3456,
              weight: 1,
              contribution: 0.016393,
            },
            {
              source: 'dense',
              sourceRank: 1,
              sourceScore: 0.8214,
              weight: 1,
              contribution: 0.016393,
            },
          ],
        },
      ],
    },
  ],
  capabilityBoundary: {
    executionMode: 'frozen_real_index_replay',
    realIndexEvaluationRun: true,
    liveQueryExecuted: false,
    modelLoadedInApi: false,
    answerPathEnabled: false,
    rerankerEvaluated: false,
  },
} as const

const rerankerSelectionFoundation = {
  status: 'RERANKER_SELECTION_RECORDED',
  artifact: {
    reportVersion: 'reranker_selection_foundation_v1',
    reportFingerprint:
      'b406f4a4357bb119a99be37cacfbf80b491372fddebf62704323dd8fc6b9a2de',
    runId:
      '8584b318b4412d320597a28092106d4c10d47f701c259b98c2c67460fbabf0cd',
    executedOn: '2026-08-03',
    experimentCommit: 'e883cd5da88e39fac9747bd5d3cee4dbed9411bb',
    configVersion: 'reranker-selection-onnx-int8-v1',
    configFingerprint:
      '02aee291d90c6d3a40f8e46fed33219d4af70d4fc3f4970acb28b00e32b4bbd7',
  },
  source: {
    datasetId: 'temporal_repurchase_heldout_foundation',
    datasetVersion: 'temporal_repurchase_heldout_foundation_v1',
    datasetFingerprint:
      '3a63732407b1dac30cd16cb4b6a71af2e00dbe6e3b4823570c25b2046487421d',
    corpusId: 'temporal_repurchase_foundation',
    corpusVersion: 'temporal_repurchase_foundation_v1',
    corpusFingerprint:
      '2c1fb60e0a775fb205a9a7e1a9af140b45dd13d0ccfbdeed7bc8992bf88a72f4',
    caseCount: 16,
    developmentCaseCount: 8,
    heldOutCaseCount: 8,
    candidatePoolStrategy: 'rrf',
    candidatePoolSize: 30,
    hybridReportFingerprint:
      '19dfa4863fbd27e44429f3fe7c0c39df800cb684c0ea338befb1486339df759f',
    hybridRunId:
      '17865974c0a3f0176eef3ccdc9d190630a671efde4f06a10f776dc4e743382e2',
    indexName: 'alphalens_filings_v002_ca866c030b4e',
    aliasName: 'alphalens_filings_foundation_current',
  },
  runtimeProfile: {
    backend: 'onnxruntime',
    executionProvider: 'CPUExecutionProvider',
    quantization: 'dynamic_qint8',
    targetIsaProfile: 'avx2',
    maximumInputTokens: 1024,
    batchSize: 2,
    rerankTopK: 30,
    finalTopK: 10,
  },
  baselineRrf: hybridMetric,
  candidates: [
    {
      candidateId: 'bge-reranker-v2-m3',
      modelId: 'BAAI/bge-reranker-v2-m3',
      modelRevision: '953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e',
      tokenizerRevision:
        '953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e',
      architecture: 'sequence_classification',
      scoreMethod: 'single_logit_sigmoid',
      runtimeFingerprint:
        'c70d70854454c1b99bd1c96a84f5597e2e205dc25341c43d05f3bb4b84ec81f5',
      runtimeIdentityVerified: true,
      development: {
        ...hybridMetric,
        recallAt5: 1,
        recallAt10: 1,
        mrr: 0.729167,
        ndcgAt10: 0.800334,
        hardNegativeOutrankRate: 0,
        zeroHitCaseCount: 0,
        failureCaseCount: 0,
      },
      heldOut: {
        ...hybridMetric,
        recallAt5: 0.8125,
        mrr: 0.645833,
        ndcgAt10: 0.695292,
        hardNegativeOutrankRate: 0.125,
        failureCaseCount: 2,
      },
      heldOutChineseRecallAt10: 0.5,
      gatePassed: false,
      gateFailureReasons: [
        'HELD_OUT_NDCG_AT_10_BELOW_RRF_BASELINE',
      ],
      ndcgAt10DeltaFromRrf: -0.000177,
      selected: false,
      observation: {
        pairCount: 480,
        maximumPairTokens: 659,
        truncatedInputCount: 0,
        scoringSeconds: 328.0795,
        pairsPerSecond: 1.46306,
      },
    },
    {
      candidateId: 'qwen3-reranker-0.6b',
      modelId: 'Qwen/Qwen3-Reranker-0.6B',
      modelRevision: 'e61197ed45024b0ed8a2d74b80b4d909f1255473',
      tokenizerRevision:
        'e61197ed45024b0ed8a2d74b80b4d909f1255473',
      architecture: 'causal_lm_yes_no',
      scoreMethod: 'yes_no_logit_softmax',
      runtimeFingerprint:
        'e6e48dcfcb3d958f2bd5925deb0f67bdfccd7cce6b07315cc6d7234be09c6eed',
      runtimeIdentityVerified: true,
      development: {
        ...hybridMetric,
        recallAt5: 1,
        recallAt10: 1,
        mrr: 0.770833,
        ndcgAt10: 0.789786,
        hardNegativeOutrankRate: 0.25,
        zeroHitCaseCount: 0,
        failureCaseCount: 2,
      },
      heldOut: {
        ...hybridMetric,
        recallAt5: 0.75,
        mrr: 0.38244,
        ndcgAt10: 0.492358,
        hardNegativeOutrankRate: 0.25,
      },
      heldOutChineseRecallAt10: 0.5,
      gatePassed: false,
      gateFailureReasons: [
        'HELD_OUT_NDCG_AT_10_BELOW_RRF_BASELINE',
      ],
      ndcgAt10DeltaFromRrf: -0.203111,
      selected: false,
      observation: {
        pairCount: 480,
        maximumPairTokens: 988,
        truncatedInputCount: 0,
        scoringSeconds: 1092.9062,
        pairsPerSecond: 0.439196,
      },
    },
  ],
  policy: {
    primaryMetric: 'held_out_ndcg_at_10',
    requireRecallAt10GteRrfBaseline: true,
    requireNdcgAt10GteRrfBaseline: true,
    maximumHeldOutZeroHitCaseCount: 1,
    maximumHeldOutHardNegativeOutrankRate: 0.25,
    minimumHeldOutZhRecallAt10: 0.5,
    tieBreakers: [
      'held_out_mrr',
      'held_out_recall_at_5',
      'held_out_hard_negative_outrank_rate_ascending',
      'scoring_seconds_ascending',
    ],
  },
  decision: {
    status: 'NO_RERANKER_PASSED',
    selectedCandidateId: null,
    passingCandidateIds: [],
    fallbackStrategy: 'rrf',
    productionApproved: false,
    retrievalQualityClaimable: false,
    rationale:
      'No reranker satisfied every pre-registered held-out non-regression and runtime gate.',
  },
  cases: [
    {
      caseId: 'aapl_2024_authorization_state',
      question: 'What share repurchase authorization did Apple disclose?',
      language: 'en',
      queryType: 'amount',
      split: 'development',
      companyCode: 'AAPL',
      rrfFirstRelevantRank: 3,
      candidates: [
        {
          candidateId: 'bge-reranker-v2-m3',
          firstRelevantRank: 1,
          firstHardNegativeRank: 8,
          failureCodes: [],
        },
        {
          candidateId: 'qwen3-reranker-0.6b',
          firstRelevantRank: 4,
          firstHardNegativeRank: 2,
          failureCodes: ['HARD_NEGATIVE_OUTRANKED_POSITIVE'],
        },
      ],
    },
    {
      caseId: 'nvda_2025_q2_repurchase_state',
      question:
        'What share repurchase authorization remained available to NVIDIA?',
      language: 'en',
      queryType: 'amount',
      split: 'held_out',
      companyCode: 'NVDA',
      rrfFirstRelevantRank: 1,
      candidates: [
        {
          candidateId: 'bge-reranker-v2-m3',
          firstRelevantRank: 1,
          firstHardNegativeRank: 9,
          failureCodes: [],
        },
        {
          candidateId: 'qwen3-reranker-0.6b',
          firstRelevantRank: 2,
          firstHardNegativeRank: 6,
          failureCodes: [],
        },
      ],
    },
  ],
  capabilityBoundary: {
    rerankerEvaluated: true,
    rerankerSelected: false,
    frozenDebugReplayAvailable: true,
    rrfRemainsRecommended: true,
    liveQueryApiAvailable: false,
    modelLoadedInApi: false,
    productRetrievalAvailable: false,
    contextCompilerAvailable: false,
    answerPathEnabled: false,
    productionApproved: false,
    retrievalQualityClaimable: false,
  },
  limitations: [
    'One company-held-out foundation observation; no final test.',
  ],
} as const

const rerankerSelectedFoundation = {
  ...rerankerSelectionFoundation,
  candidates: [
    {
      ...rerankerSelectionFoundation.candidates[0],
      heldOut: {
        ...rerankerSelectionFoundation.candidates[0].heldOut,
        ndcgAt10: 0.705,
      },
      gatePassed: true,
      gateFailureReasons: [],
      ndcgAt10DeltaFromRrf: 0.009531,
      selected: true,
    },
    rerankerSelectionFoundation.candidates[1],
  ],
  decision: {
    ...rerankerSelectionFoundation.decision,
    status: 'RERANKER_FOUNDATION_SELECTED',
    selectedCandidateId: 'bge-reranker-v2-m3',
    passingCandidateIds: ['bge-reranker-v2-m3'],
  },
  capabilityBoundary: {
    ...rerankerSelectionFoundation.capabilityBoundary,
    rerankerSelected: true,
  },
} as const

const rerankerDebugCase = {
  status: 'FROZEN_RERANKER_REPLAY',
  reportRunId:
    '8584b318b4412d320597a28092106d4c10d47f701c259b98c2c67460fbabf0cd',
  reportFingerprint:
    'b406f4a4357bb119a99be37cacfbf80b491372fddebf62704323dd8fc6b9a2de',
  query: retrievalDebugCase.query,
  split: 'held_out',
  lanes: [
    {
      strategy: 'rrf',
      metrics: { ...hybridMetric, caseCount: 1 },
      gatePassed: null,
      results: [
        {
          rank: 1,
          score: 0.032258,
          rrfRank: 1,
          rrfScore: 0.032258,
          rankMovement: 0,
          chunkId: `chunk_${'1'.repeat(32)}`,
          parentChunkId: `parent_${'2'.repeat(32)}`,
          documentId: 'document_nvidia_fy2025_q2_10q',
          companyCode: 'NVDA',
          pageNumber: 30,
          sectionPath: ['Share repurchase'],
          contentExcerpt:
            'NVIDIA disclosed the remaining authorization under its repurchase program.',
          sourceSpans: retrievalDebugCase.lanes[0].results[0].sourceSpans,
        },
      ],
    },
    {
      strategy: 'bge-reranker-v2-m3',
      metrics: { ...hybridMetric, caseCount: 1 },
      gatePassed: false,
      results: [
        {
          rank: 1,
          score: 0.981014,
          rrfRank: 3,
          rrfScore: 0.016393,
          rankMovement: 2,
          chunkId: `chunk_${'3'.repeat(32)}`,
          parentChunkId: `parent_${'4'.repeat(32)}`,
          documentId: 'document_nvidia_fy2025_q2_10q',
          companyCode: 'NVDA',
          pageNumber: 24,
          sectionPath: ['Capital return'],
          contentExcerpt:
            'The filing reports repurchases and remaining authorization.',
          sourceSpans: retrievalDebugCase.lanes[0].results[0].sourceSpans,
        },
      ],
    },
    {
      strategy: 'qwen3-reranker-0.6b',
      metrics: {
        ...hybridMetric,
        caseCount: 1,
        mrr: 0.5,
        ndcgAt10: 0.63093,
      },
      gatePassed: false,
      results: [
        {
          rank: 1,
          score: 0.999168,
          rrfRank: 2,
          rrfScore: 0.016129,
          rankMovement: 1,
          chunkId: `chunk_${'5'.repeat(32)}`,
          parentChunkId: `parent_${'6'.repeat(32)}`,
          documentId: 'document_nvidia_fy2025_q2_10q',
          companyCode: 'NVDA',
          pageNumber: 28,
          sectionPath: ['Liquidity'],
          contentExcerpt:
            'The filing describes capital allocation and liquidity context.',
          sourceSpans: retrievalDebugCase.lanes[0].results[0].sourceSpans,
        },
      ],
    },
  ],
  capabilityBoundary: {
    executionMode: 'frozen_reranker_selection_replay',
    realRerankerEvaluationRun: true,
    liveQueryExecuted: false,
    modelLoadedInApi: false,
    contextCompilerAvailable: false,
    answerPathEnabled: false,
    productionApproved: false,
  },
} as const

const document = {
  documentId: 'document_apple_2024_10k',
  companyCode: 'AAPL',
  companyName: 'Apple Inc.',
  title: 'Apple Inc. 2024 Form 10-K',
  documentType: '10-K',
  publishedDate: '2024-11-01',
  sourceName: 'Apple Investor Relations',
  sourceUrl: 'https://example.com/apple-2024-10k.pdf',
  sourceHash:
    'sha256:319e1217afe72f194575e63350ea6c813eaf5caf0c24e59ce8b221fc1b3ea0d4',
  contentUrl: '/api/v1/documents/document_apple_2024_10k/content',
  contentAvailable: true,
}

const snapshot: ResearchTaskSnapshot = {
  taskId: 'task_fixture_apple_2024_buyback',
  traceId: 'trace_fixture_apple_2024_buyback',
  schemaVersion: '1.0',
  query: SUPPORTED_RESEARCH_QUERY,
  route: 'fixture',
  status: 'COMPLETED',
  answer: {
    status: 'ANSWERABLE',
    summary:
      '苹果在 2024 年 5 月宣布新的股票回购计划，董事会授权的回购上限为 1,100 亿美元。',
    claims: [
      {
        claimId: 'claim_buyback_authorization',
        text: '该新增股票回购计划的董事会授权上限为 1,100 亿美元。',
        evidenceIds: ['E1'],
        supportStatus: 'SUPPORTED',
      },
    ],
    calculations: [],
    assumptions: [
      '回答中的金额表示董事会授权上限，不等同于公司已经完成的实际回购金额。',
    ],
    conflicts: [],
    limitations: [
      '当前研究回答仍使用固定公开文档 Fixture，没有执行实时检索、版本判断或模型生成。',
    ],
  },
  citations: [citation],
  documents: [document],
  execution: {
    mode: 'deterministic_fixture',
    retrievalPerformed: false,
    modelCalled: false,
    citationResolution: 'server_fixture',
  },
  trace: [
    {
      sequence: 1,
      code: 'request.validated',
      label: '请求边界已验证',
      detail: '固定问题已验证。',
      status: 'COMPLETED',
    },
  ],
}

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function getRequestDetails(
  input: RequestInfo | URL,
): { pathname: string } {
  const requestUrl =
    typeof input === 'string'
      ? input
      : input instanceof URL
        ? input.toString()
        : input.url

  return {
    pathname: new URL(requestUrl, 'http://localhost').pathname,
  }
}

describe('AlphaLens M11 research workbench', () => {
  let rejectResearchRequest = false
  let rejectRetrievalEvalRequest = false
  let rejectTemporalCorpusRequest = false
  let rejectEmbeddingSelectionRequest = false
  let rejectIndexFoundationRequest = false
  let rejectHybridRetrievalRequest = false
  let rejectRerankerSelectionRequest = false
  let selectRerankerCandidate = false

  beforeEach(() => {
    rejectResearchRequest = false
    rejectRetrievalEvalRequest = false
    rejectTemporalCorpusRequest = false
    rejectEmbeddingSelectionRequest = false
    rejectIndexFoundationRequest = false
    rejectHybridRetrievalRequest = false
    rejectRerankerSelectionRequest = false
    selectRerankerCandidate = false
    vi.stubGlobal(
      'fetch',
      vi.fn(
        (input: RequestInfo | URL) => {
          const request = getRequestDetails(input)

          if (request.pathname === '/api/v1/health/live') {
            return Promise.resolve(
              jsonResponse({
                status: 'ok',
                service: 'api',
                environment: 'test',
              }),
            )
          }

          if (request.pathname === '/api/v1/research/tasks') {
            if (rejectResearchRequest) {
              return Promise.resolve(
                jsonResponse(
                  {
                    detail: {
                      code: 'fixture_query_not_supported',
                      message: '当前 Fixture 只支持界面中提供的固定研究问题。',
                      supportedQuery: SUPPORTED_RESEARCH_QUERY,
                    },
                  },
                  422,
                ),
              )
            }

            return Promise.resolve(
              jsonResponse(
                {
                  taskId: snapshot.taskId,
                  status: 'COMPLETED',
                  snapshotUrl: `/api/v1/research/tasks/${snapshot.taskId}`,
                  eventsUrl: null,
                },
                201,
              ),
            )
          }

          if (
            request.pathname ===
            `/api/v1/research/tasks/${snapshot.taskId}`
          ) {
            return Promise.resolve(jsonResponse(snapshot))
          }

          if (
            request.pathname ===
            `/api/v1/citations/${citation.citationId}`
          ) {
            return Promise.resolve(jsonResponse({ citation, document }))
          }

          if (
            request.pathname ===
            `/api/v1/documents/${document.documentId}/parse`
          ) {
            return Promise.resolve(jsonResponse(documentParse))
          }

          if (
            request.pathname ===
            `/api/v1/documents/${document.documentId}/chunks`
          ) {
            return Promise.resolve(jsonResponse(documentChunks))
          }

          if (
            request.pathname ===
            `/api/v1/documents/${document.documentId}/index`
          ) {
            return Promise.resolve(jsonResponse(documentIndex))
          }

          if (
            request.pathname ===
            '/api/v1/evaluations/retrieval/foundation'
          ) {
            if (rejectRetrievalEvalRequest) {
              return Promise.resolve(
                jsonResponse(
                  {
                    detail: {
                      code: 'retrieval_eval_foundation_integrity_error',
                      message:
                        '评测集、实验报告或候选模型门禁的身份无法验证。',
                    },
                  },
                  500,
                ),
              )
            }
            return Promise.resolve(jsonResponse(retrievalEvalFoundation))
          }

          if (
            request.pathname ===
            '/api/v1/corpora/temporal/foundation'
          ) {
            if (rejectTemporalCorpusRequest) {
              return Promise.resolve(
                jsonResponse(
                  {
                    detail: {
                      code: 'temporal_corpus_foundation_integrity_error',
                      message:
                        '时序语料、批处理报告或 held-out 数据集身份无法验证。',
                    },
                  },
                  500,
                ),
              )
            }
            return Promise.resolve(jsonResponse(temporalCorpusFoundation))
          }

          if (
            request.pathname ===
            '/api/v1/evaluations/embedding-selection/foundation'
          ) {
            if (rejectEmbeddingSelectionRequest) {
              return Promise.resolve(
                jsonResponse(
                  {
                    detail: {
                      code: 'embedding_selection_report_artifact_error',
                      message:
                        'M8 候选模型评测报告缺失、损坏或身份无效。',
                    },
                  },
                  500,
                ),
              )
            }
            return Promise.resolve(
              jsonResponse(embeddingSelectionFoundation),
            )
          }

          if (request.pathname === '/api/v1/indexes/foundation') {
            if (rejectIndexFoundationRequest) {
              return Promise.resolve(
                jsonResponse(
                  {
                    detail: {
                      code: 'foundation_index_live_state_drift',
                      message:
                        'M9 物理索引、文档数或 Alias 与发布报告不一致。',
                    },
                  },
                  500,
                ),
              )
            }
            return Promise.resolve(jsonResponse(indexFoundation))
          }

          if (
            request.pathname ===
            '/api/v1/evaluations/retrieval/hybrid/foundation'
          ) {
            if (rejectHybridRetrievalRequest) {
              return Promise.resolve(
                jsonResponse(
                  {
                    detail: {
                      code: 'hybrid_retrieval_identity_drift',
                      message:
                        'M10 Dataset、Corpus、Index 或实验身份发生漂移。',
                    },
                  },
                  500,
                ),
              )
            }
            return Promise.resolve(
              jsonResponse(hybridRetrievalFoundation),
            )
          }

          if (
            request.pathname.startsWith(
              '/api/v1/retrieval/debug/cases/',
            )
          ) {
            return Promise.resolve(jsonResponse(retrievalDebugCase))
          }

          if (
            request.pathname ===
            '/api/v1/evaluations/reranker-selection/foundation'
          ) {
            if (rejectRerankerSelectionRequest) {
              return Promise.resolve(
                jsonResponse(
                  {
                    detail: {
                      code: 'reranker_selection_artifact_error',
                      message:
                        'M11 Config、Report、M10 或实时索引状态无法验证。',
                    },
                  },
                  500,
                ),
              )
            }
            return Promise.resolve(
              jsonResponse(
                selectRerankerCandidate
                  ? rerankerSelectedFoundation
                  : rerankerSelectionFoundation,
              ),
            )
          }

          if (
            request.pathname.startsWith(
              '/api/v1/reranker/debug/cases/',
            )
          ) {
            return Promise.resolve(jsonResponse(rerankerDebugCase))
          }

          return Promise.resolve(jsonResponse({ detail: 'not found' }, 404))
        },
      ),
    )
  })

  afterEach(() => {
    cleanup()
    queryClient.clear()
    useResearchWorkspaceStore.getState().resetSelection()
    vi.unstubAllGlobals()
  })

  async function renderAuditApp() {
    await import('./pages/ResearchPage')
    render(<App />)
    const auditTab = await screen.findByRole(
      'tab',
      { name: /证据审计/ },
      { timeout: 10_000 },
    )
    fireEvent.click(auditTab)
  }

  it(
    'runs the fixture and connects a claim to server citation metadata',
    async () => {
      await renderAuditApp()

    expect(
      screen.getByRole('heading', { name: /一条结论/ }),
    ).toBeInTheDocument()
    expect(screen.getByText(/No product retrieval/)).toBeInTheDocument()
    expect(await screen.findByText(/API 已连接/)).toBeInTheDocument()

    const queryForm = screen.getByLabelText('研究问题').closest('form')
    expect(queryForm).not.toBeNull()
    fireEvent.submit(queryForm)

    expect(
      await screen.findByRole('heading', {
        name: /董事会授权的回购上限为 1,100 亿美元/,
      }),
    ).toBeInTheDocument()
    expect(screen.getByText(/Retrieval:\s*not performed/)).toBeInTheDocument()
    expect(
      await screen.findByText(/authorized by the Board to purchase/),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: /打开 AlphaLens 快照/ }),
    ).toHaveAttribute('href', document.contentUrl)
    expect(screen.getByRole('link', { name: /打开官方原文/ })).toHaveAttribute(
      'href',
      document.sourceUrl,
    )
    expect(screen.getByText('VALIDATED')).toBeInTheDocument()
    expect(await screen.findByText('PARSED')).toBeInTheDocument()
    expect(screen.getByText('PyMuPDF 1.28.0')).toBeInTheDocument()
    expect(screen.getByText('2,139')).toBeInTheDocument()
    expect(screen.getByText('normalized_top_left')).toBeInTheDocument()
    expect(await screen.findByText('CHUNKED')).toBeInTheDocument()
    expect(screen.getByText('238')).toBeInTheDocument()
    expect(screen.getAllByText('394')).toHaveLength(2)
    expect(screen.getByText('parent-child-v1')).toBeInTheDocument()
    expect(
      screen.getByText(/Budget units, not model tokens/),
    ).toBeInTheDocument()
    expect(await screen.findByText('INDEXED')).toBeInTheDocument()
    expect(screen.getByText('1,024')).toBeInTheDocument()
    expect(screen.getByText('smartcn')).toBeInTheDocument()
    expect(
      screen.getAllByText('PENDING_HARD_NEGATIVE_EVAL'),
    ).toHaveLength(2)
    expect(
      screen.getByText('FOUNDATION_DEVELOPMENT_ONLY'),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/historical M5 single-document Fixture index/),
    ).toBeInTheDocument()
    expect(await screen.findByText('FOUNDATION_READY')).toBeInTheDocument()
    expect(screen.getByText('20 hard negatives')).toBeInTheDocument()
    expect(screen.getByText('zh-CN')).toBeInTheDocument()
    expect(
      screen.getByText(/Lexical BM25 pipeline smoke/),
    ).toBeInTheDocument()
    expect(
      await screen.findByText('TEMPORAL_CORPUS_READY'),
    ).toBeInTheDocument()
    expect(screen.getAllByText('10 filings')).toHaveLength(2)
    expect(screen.getAllByText('2 companies')).toHaveLength(2)
    expect(screen.getByText('8 edges')).toBeInTheDocument()
    expect(screen.getByText('MODEL_SELECTION_NOT_RUN')).toBeInTheDocument()
    expect(screen.getByText('Apple Inc.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: /NVDA held_out/ }))
    expect(screen.getByText('NVIDIA Corporation')).toBeInTheDocument()
    expect(screen.getByText('FY2025-Q1')).toBeInTheDocument()
    expect(
      screen.getByText(/Temporal RAG unavailable/),
    ).toBeInTheDocument()
    expect(
      await screen.findByText('FOUNDATION_SELECTED_FOR_INDEXING'),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('article', { name: 'BGE-M3 FAILED' }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('article', {
        name: 'Qwen3 Embedding 0.6B PASSED',
      }),
    ).toBeInTheDocument()
    expect(screen.getByText('62.5%')).toBeInTheDocument()
    expect(screen.getAllByText('87.5%').length).toBeGreaterThanOrEqual(3)
    expect(
      screen.getByText('Selected for indexing foundation'),
    ).toBeInTheDocument()
    expect(
      screen.getAllByText('production approved: false').length,
    ).toBeGreaterThanOrEqual(2)
    expect(screen.getByText('final test unavailable')).toBeInTheDocument()
    expect(
      screen.getByText('product retrieval unavailable'),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/historical M5 single-document Fixture index/),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/one local CPU cache-build observation/),
    ).toBeInTheDocument()
    expect(await screen.findByText('QWEN INDEXED')).toBeInTheDocument()
    expect(
      screen.getAllByText('alphalens_filings_foundation_current').length,
    ).toBeGreaterThanOrEqual(2)
    expect(screen.getByText('2,610 exact count')).toBeInTheDocument()
    expect(screen.getByText('Product retrieval')).toBeInTheDocument()
    expect(screen.getByText('DISABLED')).toBeInTheDocument()

    const observatory = await screen.findByRole('region', {
      name: 'Hybrid retrieval observatory',
    })
    expect(
      within(observatory).getByText('RRF GATE PASSED'),
    ).toBeInTheDocument()
    expect(
      within(observatory).getAllByText('Application RRF').length,
    ).toBeGreaterThanOrEqual(2)
    expect(
      within(observatory).getByRole('combobox', {
        name: 'Retrieval Debug Case',
      }),
    ).toHaveValue('nvda_2025_q2_repurchase_state')
    expect(
      within(observatory).getByText(
        /What share repurchase authorization remained available/,
      ),
    ).toBeInTheDocument()
    expect(
      within(observatory).getByLabelText('RRF contributions'),
    ).toBeInTheDocument()

    const rerankerAudit = await screen.findByRole('region', {
      name: 'Reranker selection audit',
    })
    expect(
      within(rerankerAudit).getByText('NO RERANKER PASSED'),
    ).toBeInTheDocument()
    expect(
      within(rerankerAudit).getByText('No reranker passed. Keep RRF.'),
    ).toBeInTheDocument()
    expect(
      within(rerankerAudit).getByRole('article', {
        name: 'Frozen RRF retained baseline',
      }),
    ).toBeInTheDocument()
    expect(
      within(rerankerAudit).getByRole('article', {
        name: 'BGE Reranker v2 M3 FAILED',
      }),
    ).toBeInTheDocument()
    expect(
      within(rerankerAudit).getByRole('article', {
        name: 'Qwen3 Reranker 0.6B FAILED',
      }),
    ).toBeInTheDocument()
    expect(
      within(rerankerAudit).getAllByText('-0.000177').length,
    ).toBeGreaterThanOrEqual(2)
    expect(
      within(rerankerAudit).getByRole('combobox', {
        name: 'Reranker Debug Case',
      }),
    ).toHaveValue('nvda_2025_q2_repurchase_state')
    expect(
      within(rerankerAudit).getByLabelText(
        'BGE Reranker reranked results',
      ),
    ).toBeInTheDocument()
    expect(within(rerankerAudit).getByText('↑ 2')).toBeInTheDocument()
      expect(
        within(rerankerAudit).getByText('model loaded in API: false'),
      ).toBeInTheDocument()
    },
    30_000,
  )

  it('explains the fixture boundary and restores the supported question', async () => {
    rejectResearchRequest = true
    await renderAuditApp()

    const queryInput = screen.getByLabelText('研究问题')
    fireEvent.change(queryInput, {
      target: { value: '请分析微软最近的回购计划。' },
    })
    const queryForm = queryInput.closest('form')
    expect(queryForm).not.toBeNull()
    fireEvent.submit(queryForm)

    expect(
      await screen.findByText('当前 Fixture 只支持界面中提供的固定研究问题。'),
    ).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: '恢复支持的问题' }))

    expect(queryInput).toHaveValue(SUPPORTED_RESEARCH_QUERY)
  })

  it('fails closed when the Eval audit artifacts cannot be verified', async () => {
    rejectRetrievalEvalRequest = true
    await renderAuditApp()

    const queryForm = screen.getByLabelText('研究问题').closest('form')
    expect(queryForm).not.toBeNull()
    fireEvent.submit(queryForm)

    expect(await screen.findByText('UNAVAILABLE')).toBeInTheDocument()
    expect(
      screen.getByText(
        'Gold Dataset、Baseline Report 或候选模型门禁的身份无法验证。',
      ),
    ).toBeInTheDocument()
    expect(
      screen.getByText('FOUNDATION_DEVELOPMENT_ONLY'),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/historical M5 single-document Fixture index/),
    ).toBeInTheDocument()
    expect(screen.queryByText('FOUNDATION_READY')).not.toBeInTheDocument()
  })

  it('fails closed when temporal corpus identities cannot be verified', async () => {
    rejectTemporalCorpusRequest = true
    await renderAuditApp()

    const queryForm = screen.getByLabelText('研究问题').closest('form')
    expect(queryForm).not.toBeNull()
    fireEvent.submit(queryForm)

    expect(
      await screen.findByText(
        /Corpus、Batch Report 或 held-out Dataset/,
        undefined,
        { timeout: 5_000 },
      ),
    ).toBeInTheDocument()
    expect(
      screen.queryByText('TEMPORAL_CORPUS_READY'),
    ).not.toBeInTheDocument()
    expect(
      screen.getByText('FOUNDATION_READY'),
    ).toBeInTheDocument()
  })

  it('fails closed when embedding selection identities cannot be verified', async () => {
    rejectEmbeddingSelectionRequest = true
    await renderAuditApp()

    const queryForm = screen.getByLabelText('研究问题').closest('form')
    expect(queryForm).not.toBeNull()
    fireEvent.submit(queryForm)

    expect(
      await screen.findByText('Selection report unavailable'),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/不会展示候选胜负/),
    ).toBeInTheDocument()
    expect(
      screen.queryByText('Selected for indexing foundation'),
    ).not.toBeInTheDocument()
    expect(
      await screen.findByText('TEMPORAL_CORPUS_READY'),
    ).toBeInTheDocument()
  })

  it('fails closed when the live M9 index cannot be verified', async () => {
    rejectIndexFoundationRequest = true
    await renderAuditApp()

    const queryForm = screen.getByLabelText('研究问题').closest('form')
    expect(queryForm).not.toBeNull()
    fireEvent.submit(queryForm)

    expect(
      await screen.findByText('Foundation index unavailable'),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/不会把模型选型\s*结果显示为已发布索引/),
    ).toBeInTheDocument()
    expect(screen.queryByText('QWEN INDEXED')).not.toBeInTheDocument()
    expect(
      await screen.findByText('FOUNDATION_SELECTED_FOR_INDEXING'),
    ).toBeInTheDocument()
  })

  it('fails closed when the M10 Hybrid Retrieval report drifts', async () => {
    rejectHybridRetrievalRequest = true
    await renderAuditApp()

    const queryForm = screen.getByLabelText('研究问题').closest('form')
    expect(queryForm).not.toBeNull()
    fireEvent.submit(queryForm)

    expect(
      await screen.findByText('Hybrid retrieval report unavailable'),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/不会展示 RRF 通过结论/),
    ).toBeInTheDocument()
    expect(
      screen.queryByText('RRF GATE PASSED'),
    ).not.toBeInTheDocument()
    expect(await screen.findByText('QWEN INDEXED')).toBeInTheDocument()
  })

  it('renders a selected foundation reranker without enabling production', async () => {
    selectRerankerCandidate = true
    await renderAuditApp()

    const queryForm = screen.getByLabelText('研究问题').closest('form')
    expect(queryForm).not.toBeNull()
    fireEvent.submit(queryForm)

    const rerankerAudit = await screen.findByRole('region', {
      name: 'Reranker selection audit',
    })
    expect(
      await within(rerankerAudit).findByText(
        'BGE Reranker v2 M3 passed the foundation gate.',
      ),
    ).toBeInTheDocument()
    expect(
      within(rerankerAudit).getByRole('article', {
        name: 'BGE Reranker v2 M3 PASSED',
      }),
    ).toBeInTheDocument()
    expect(
      within(rerankerAudit).getByText('reranker selected: true'),
    ).toBeInTheDocument()
    expect(
      within(rerankerAudit).getByText('production approved: false'),
    ).toBeInTheDocument()
  })

  it('fails closed when the M11 Reranker audit cannot be verified', async () => {
    rejectRerankerSelectionRequest = true
    await renderAuditApp()

    const queryForm = screen.getByLabelText('研究问题').closest('form')
    expect(queryForm).not.toBeNull()
    fireEvent.submit(queryForm)

    expect(
      await screen.findByText('Reranker selection report unavailable'),
    ).toBeInTheDocument()
    expect(
      screen.getByText(/不会展示模型淘汰结论/),
    ).toBeInTheDocument()
    expect(
      screen.queryByText('No reranker passed. Keep RRF.'),
    ).not.toBeInTheDocument()
    expect(
      await screen.findByText('RRF GATE PASSED'),
    ).toBeInTheDocument()
  })
})
