import { NodeType } from './types'

export const TYPE_GROUP: Record<NodeType, 'Symptom' | 'Diagnosis' | 'Complication' | 'Treatment'> = {
  Symptom: 'Symptom',
  Diagnosis: 'Diagnosis',
  Complication: 'Complication',
  'Treatment-Medication': 'Treatment',
  'Treatment-Examination': 'Treatment',
  'Treatment-Other': 'Treatment'
}
export const FILL = { Symptom: '#F9D9A6', Diagnosis: '#E3CBEA', Complication: '#A9D0EE', Treatment: '#D7EBC9' }
export const STROKE = { Symptom: '#E0A84E', Diagnosis: '#B48CC2', Complication: '#5E9FD1', Treatment: '#8DBB72' }
export const HL = { Symptom: '#FBE2B8', Diagnosis: '#EEDDF3', Complication: '#CFE4F6', Treatment: '#E3F1D8' }
export const fillOf = (t: NodeType) => FILL[TYPE_GROUP[t]]
export const strokeOf = (t: NodeType) => STROKE[TYPE_GROUP[t]]
export const hlOf = (t: NodeType) => HL[TYPE_GROUP[t]]
export const typeLabel = (t: NodeType) =>
  t.startsWith('Treatment-') ? `Treatment (${t.replace('Treatment-', '')})` : t
