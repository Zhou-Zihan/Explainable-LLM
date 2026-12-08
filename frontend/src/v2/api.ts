import axios from 'axios'
import { CaseMaterial } from './types'

const prefix = '/api'

export const getCase = (key: number) =>
  axios.get<CaseMaterial>(`${prefix}/study/case/${key}`).then((r) => r.data)
export const getConfig = () => axios.get(`${prefix}/study/config`).then((r) => r.data)
export const getPlan = (pid: string) => axios.get(`${prefix}/study/plan/${pid}`).then((r) => r.data)
export const logEvent = (participant: string, event: string, data: Record<string, unknown> = {}) =>
  axios
    .post(`${prefix}/study/log`, { participant, event, client_time: Date.now(), ...data })
    .catch(() => undefined)
