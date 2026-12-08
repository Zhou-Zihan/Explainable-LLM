export type NodeType =
  | 'Symptom'
  | 'Diagnosis'
  | 'Complication'
  | 'Treatment-Medication'
  | 'Treatment-Examination'
  | 'Treatment-Other'

export interface Turn {
  user: string
  assistant: string
  tuples: Record<string, string[]>[]
}
export interface NodeInfo {
  id: string
  type: NodeType
  label: string
  aliases: string[]
  first_turn: number
}
export interface ViewNode {
  id: string
  type: NodeType
  label: string
  current: boolean
  new: boolean
}
export interface ViewEdge {
  source: string
  target: string
  current: boolean
  status: 'confirmed' | 'unconfirmed'
  evidence_source: string | null
  relation: string | null
  matched?: string
}
export interface Conflict {
  kind: 'drug-condition' | 'drug-drug' | 'drug-food'
  source: string
  level: string
  nodes: string[]
  description: string
}
export interface View {
  turn: number
  nodes: ViewNode[]
  edges: ViewEdge[]
  conflicts: Conflict[]
}
export interface Span {
  turn: number
  role: 'user' | 'assistant'
  start: number
  end: number
}
export interface WebResult {
  title: string
  snippet: string
  link: string
  domain: string
}
export interface Evidence {
  element: string
  type: NodeType
  umls: {
    cui: string
    name: string
    definition: string
    definition_source: string | null
    related: Record<string, string[]>
  } | null
  drugbank: {
    drugbank_id: string
    name: string
    description: string
    indication: string
    toxicity: string
    food_interactions: string[]
    products: string[]
    n_drug_interactions: number
    sample_interactions: { drug: string; description: string }[]
  } | null
  contraindications: { condition: string; level: string; source: string }[]
  web: {
    query: string
    answer_box: { text: string; link?: string } | null
    knowledge_graph: { title: string; text: string; link?: string } | null
    results: WebResult[]
  } | null
}
export interface CaseMaterial {
  key: number
  role: string
  question: string
  options: string[]
  turns: Turn[]
  nodes: NodeInfo[]
  views: View[]
  evidence: Record<string, Evidence>
  highlights: Record<string, Span[]>
}
export type LogFn = (event: string, data?: Record<string, unknown>) => void
