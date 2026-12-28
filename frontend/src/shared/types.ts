export interface SelectOption {
  label: string
  value: string
  period?: string | null
  disabled?: boolean
}

export interface ActivityItem {
  Value: string
  Display: string
  Drop: string
  DropName: string
  ActivityName?: string
  EndTime?: string
  Activity?: {
    Tip?: string
    StageName?: string
    UtcStartTime?: string
    UtcExpireTime?: string
    TimeZone?: number
  }
}

export interface CultivatePreviewItem {
  itemId: string
  name: string
  count: number
  stage?: string | null
  expectedSanity?: number | null
}

export interface CultivateOperatorProgression {
  operatorId: string
  source: string
  elite: number
  level: number
  skillLevel?: number | null
  masteries: Record<string, number>
  modules: Record<string, number>
}

export interface CultivatePreviewOut {
  code?: number
  status?: string
  message?: string
  stages: CultivatePreviewItem[]
  demands: CultivatePreviewItem[]
  unobtainable: CultivatePreviewItem[]
  totalExpectedSanity?: number | null
  hasProgression: boolean
  progressions: CultivateOperatorProgression[]
  hasInventory: boolean
}

export const MaaCopilotSourceIn = {
  source: {
    ALL: 'all',
    AUTHOR: 'author',
    SET: 'set',
    COPILOT: 'copilot',
  },
  action: {
    LOAD: 'load',
    REFRESH: 'refresh',
    STATUS: 'status',
  },
} as const

export interface MaaCopilotSourceIn {
  source?: 'all' | 'author' | 'set' | 'copilot'
  query?: string
  action?: 'load' | 'refresh' | 'status'
}

export interface MaaCopilotSourceOut {
  code?: number
  status?: string
  message?: string
  running: boolean
  loaded: number
  total: number
  count: number
  updatedAt: number
  downloadedAt: number
  dataSource: 'data-center' | 'github' | 'copilot' | 'unknown'
  available: boolean
  error: string
}

export interface MaaCopilotGoal {
  kind: 'elite' | 'skill' | 'mastery' | 'module'
  target_id: string
  to_level: number
}

export interface MaaCopilotOperator {
  operatorId: string
  name: string
  owned: boolean
  optional: boolean
  demand: number
  currentElite: number
  currentLevel: number
  targetElite: number
  targetLevel: number
  manualLevel: boolean
  goals: MaaCopilotGoal[]
}

export interface MaaCopilotAssignment {
  id: number
  title: string
  stage: string
  author: string
  state: 'ready' | 'training' | 'missing' | 'unknown'
  missingOperators: string[]
  missingAlternatives: string[][]
  gaps: string[]
  plannedReady: boolean
}

export interface MaaCopilotAnalyzeIn {
  scriptId: string
  userId: string
  bindingKey?: string
  source?: 'all' | 'author' | 'set' | 'copilot'
  query?: string
  coverage?: number
  requireModules?: boolean
  ignoreLevelGaps?: boolean
}

export interface MaaCopilotAnalyzeOut {
  code?: number
  status?: string
  message?: string
  bindingKey: string
  total: number
  analyzable: number
  ready: number
  trainable: number
  projectedReady: number
  missing: number
  unknown: number
  stageCount: number
  capturedAt: number
  updatedAt: number
  operators: MaaCopilotOperator[]
  assignments: MaaCopilotAssignment[]
}
