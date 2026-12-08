import React, { useCallback, useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { Button, Input, Spin } from 'antd'
import { getCase } from './api'
import { CaseMaterial } from './types'
import MedCheckView from './components/MedCheckView'
import BaselineView from './components/BaselineView'

const CASES = [16, 112, 108, 94, 83, 36, 74, 4]

export function Home() {
  const [pid, setPid] = useState('')
  const nav = useNavigate()
  return (
    <div className="study-page">
      <h2>MedCheck user study</h2>
      <p>Enter the participant ID (e.g. P01) to start a session.</p>
      <Input
        style={{ width: 200, marginRight: 8 }}
        value={pid}
        onChange={(e) => setPid(e.target.value.trim())}
        onPressEnter={() => pid && nav(`/study/${pid}`)}
        placeholder="P01"
      />
      <Button type="primary" disabled={!pid} onClick={() => nav(`/study/${pid}`)}>
        Start session
      </Button>
      <h3 style={{ marginTop: 32 }}>Experimenter preview</h3>
      {CASES.map((k) => (
        <div key={k}>
          Case {k}: <a href={`/medcheck/${k}`}>MedCheck</a> · <a href={`/baseline/${k}`}>Text-only</a>
        </div>
      ))}
    </div>
  )
}

export function CaseDemo({ mode }: { mode: 'medcheck' | 'baseline' }) {
  const { key = '112' } = useParams()
  const [m, setM] = useState<CaseMaterial | null>(null)
  const [revealed, setRevealed] = useState(0)
  useEffect(() => {
    setM(null)
    setRevealed(0)
    getCase(Number(key)).then(setM)
  }, [key])
  const log = useCallback(() => undefined, [])
  if (!m) return <Spin className="center-spin" />
  return (
    <div className="demo">
      <div className="header">
        <span className="brand">⊕ MedCheck</span>
        <span className="muted">
          Case {m.key} · {m.question}
        </span>
      </div>
      {mode === 'medcheck' ? (
        <MedCheckView material={m} revealed={revealed} onReveal={() => setRevealed(revealed + 1)} log={log} />
      ) : (
        <BaselineView material={m} revealed={revealed} onReveal={() => setRevealed(revealed + 1)} />
      )}
    </div>
  )
}
