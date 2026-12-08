import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'
import { Alert, Button, Input, Modal, Radio, Slider, Spin } from 'antd'
import { getCase, getConfig, getPlan, logEvent } from '../api'
import { CaseMaterial } from '../types'
import MedCheckView from '../components/MedCheckView'
import BaselineView from '../components/BaselineView'

type Interface = 'medcheck' | 'baseline'
type Step =
  | { kind: 'intro' }
  | { kind: 'case'; interface: Interface; caseKey: number; practice: boolean; index?: number; block: number }
  | { kind: 'questionnaire'; interface: Interface; block: number }
  | { kind: 'final' }
  | { kind: 'done' }

const IFACE_NAME: Record<Interface, string> = { medcheck: 'Interface A', baseline: 'Interface B' }

function buildSteps(plan: any): Step[] {
  const steps: Step[] = [{ kind: 'intro' }]
  let index = 0
  plan.blocks.forEach((b: any, bi: number) => {
    steps.push({ kind: 'case', interface: b.interface, caseKey: plan.practice_case, practice: true, block: bi })
    b.cases.forEach((k: number) => {
      index += 1
      steps.push({ kind: 'case', interface: b.interface, caseKey: k, practice: false, index, block: bi })
    })
    steps.push({ kind: 'questionnaire', interface: b.interface, block: bi })
  })
  steps.push({ kind: 'final' }, { kind: 'done' })
  return steps
}

const fmt = (s: number) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`

function CaseStep(props: {
  pid: string
  step: Extract<Step, { kind: 'case' }>
  config: any
  onDone: () => void
}) {
  const { pid, step, config, onDone } = props
  const [material, setMaterial] = useState<CaseMaterial | null>(null)
  const [revealed, setRevealed] = useState(0)
  const [elapsed, setElapsed] = useState(0)
  const [open, setOpen] = useState(false)
  const [answers, setAnswers] = useState<Record<string, any>>({})
  const start = useRef(Date.now())
  const ctx = { case: step.caseKey, interface: step.interface, practice: step.practice, block: step.block }
  const log = useCallback((event: string, data: Record<string, unknown> = {}) => logEvent(pid, event, { ...ctx, ...data }), [
    pid,
    step
  ])

  useEffect(() => {
    getCase(step.caseKey).then((m) => {
      setMaterial(m)
      start.current = Date.now()
      log('case_start')
    })
    const t = window.setInterval(() => setElapsed((Date.now() - start.current) / 1000), 1000)
    return () => window.clearInterval(t)
  }, [step])

  if (!material) return <Spin className="center-spin" />
  const allRevealed = revealed >= material.turns.length
  const limit = config.case_time_limit_sec
  const required = config.case_questions.filter((q: any) => !q.optional)
  const complete = required.every((q: any) => answers[q.id] !== undefined && String(answers[q.id]).trim() !== '')

  const reveal = () => {
    log('reveal_turn', { turn: revealed + 1, t: (Date.now() - start.current) / 1000 })
    setRevealed(revealed + 1)
  }
  const submit = () => {
    log('case_answers', { answers, time_sec: (Date.now() - start.current) / 1000, revealed })
    setOpen(false)
    onDone()
  }

  return (
    <div className="study-case">
      <div className="study-bar">
        <span className="study-title">
          {step.practice ? 'Practice case' : `Case ${step.index} of 4`} · {IFACE_NAME[step.interface]}
        </span>
        <span className="study-q">Question: {material.question}</span>
        {!step.practice && (
          <span className={elapsed > limit ? 'timer over' : 'timer'}>
            {fmt(elapsed)} / {fmt(limit)}
          </span>
        )}
        <Button type="primary" disabled={!allRevealed} onClick={() => setOpen(true)}>
          {allRevealed ? 'Answer' : 'Reveal all information to answer'}
        </Button>
      </div>
      {step.interface === 'medcheck' ? (
        <MedCheckView material={material} revealed={revealed} onReveal={reveal} log={log} />
      ) : (
        <BaselineView material={material} revealed={revealed} onReveal={reveal} />
      )}
      <Modal
        open={open}
        title={step.practice ? 'Practice answers (not scored)' : 'Your answers'}
        onCancel={() => setOpen(false)}
        width={680}
        footer={[
          <Button key="back" onClick={() => setOpen(false)}>
            Back to the case
          </Button>,
          <Button key="ok" type="primary" disabled={!complete} onClick={submit}>
            Submit and continue
          </Button>
        ]}
      >
        {config.case_questions.map((q: any) => (
          <div key={q.id} className="q-block">
            <div className="q-text">
              {q.text} {!q.optional && <span className="req">*</span>}
            </div>
            {q.type === 'choice' && (
              <Radio.Group value={answers[q.id]} onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })}>
                {q.options.map((o: string) => (
                  <Radio key={o} value={o}>
                    {o}
                  </Radio>
                ))}
              </Radio.Group>
            )}
            {q.type === 'option' && (
              <Radio.Group
                value={answers[q.id]}
                onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })}
                className="vertical-radio"
              >
                {material.options.map((o, i) => (
                  <Radio key={i} value={String.fromCharCode(65 + i)}>
                    ({String.fromCharCode(65 + i)}) {o}
                  </Radio>
                ))}
              </Radio.Group>
            )}
            {q.type === 'text' && (
              <Input.TextArea
                rows={4}
                value={answers[q.id]}
                onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })}
              />
            )}
            {q.type === 'scale' && (
              <div className="scale">
                <span className="muted small">{q.min_label}</span>
                <Radio.Group value={answers[q.id]} onChange={(e) => setAnswers({ ...answers, [q.id]: e.target.value })}>
                  {Array.from({ length: q.max - q.min + 1 }, (_, i) => q.min + i).map((v) => (
                    <Radio key={v} value={v}>
                      {v}
                    </Radio>
                  ))}
                </Radio.Group>
                <span className="muted small">{q.max_label}</span>
              </div>
            )}
          </div>
        ))}
      </Modal>
    </div>
  )
}

function Questionnaire(props: { pid: string; step: Extract<Step, { kind: 'questionnaire' }>; config: any; onDone: () => void }) {
  const { pid, step, config, onDone } = props
  const [tlx, setTlx] = useState<Record<string, number>>({})
  const [lik, setLik] = useState<Record<string, number>>({})
  const done = config.nasa_tlx.every((q: any) => tlx[q.id] !== undefined) && config.likert.every((q: any) => lik[q.id] !== undefined)
  return (
    <div className="study-page">
      <h2>Questionnaire: {IFACE_NAME[step.interface]}</h2>
      <p>Please rate the two cases you just completed with {IFACE_NAME[step.interface]}.</p>
      <h3>Workload (NASA-TLX)</h3>
      {config.nasa_tlx.map((q: any) => (
        <div key={q.id} className="q-block">
          <div className="q-text">{q.text}</div>
          <div className="tlx-row">
            <span className="muted small">{q.low}</span>
            <Slider
              min={0}
              max={100}
              step={5}
              value={tlx[q.id]}
              onChange={(v: number) => setTlx({ ...tlx, [q.id]: v })}
              className={tlx[q.id] === undefined ? 'slider-unset' : ''}
            />
            <span className="muted small">{q.high}</span>
          </div>
        </div>
      ))}
      <h3>Your experience</h3>
      <table className="likert-table">
        <thead>
          <tr>
            <th />
            {config.likert_scale.map((s: string) => (
              <th key={s}>{s}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {config.likert.map((q: any) => (
            <tr key={q.id}>
              <td className="likert-q">{q.text}</td>
              {config.likert_scale.map((_: string, i: number) => (
                <td key={i}>
                  <Radio checked={lik[q.id] === i + 1} onChange={() => setLik({ ...lik, [q.id]: i + 1 })} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <Button
        type="primary"
        disabled={!done}
        onClick={() => {
          logEvent(pid, 'questionnaire', { interface: step.interface, block: step.block, nasa_tlx: tlx, likert: lik })
          onDone()
        }}
      >
        Submit and continue
      </Button>
    </div>
  )
}

function Final(props: { pid: string; config: any; onDone: () => void }) {
  const [ans, setAns] = useState<Record<string, any>>({})
  const qs = props.config.final_questions
  const done = qs.every((q: any) => q.optional || ans[q.id])
  return (
    <div className="study-page">
      <h2>Final questions</h2>
      {qs.map((q: any) => (
        <div key={q.id} className="q-block">
          <div className="q-text">{q.text}</div>
          {q.type === 'choice' ? (
            <Radio.Group value={ans[q.id]} onChange={(e) => setAns({ ...ans, [q.id]: e.target.value })} className="vertical-radio">
              {q.options.map((o: string) => (
                <Radio key={o} value={o}>
                  {o}
                </Radio>
              ))}
            </Radio.Group>
          ) : (
            <Input.TextArea rows={4} value={ans[q.id]} onChange={(e) => setAns({ ...ans, [q.id]: e.target.value })} />
          )}
        </div>
      ))}
      <Button
        type="primary"
        disabled={!done}
        onClick={() => {
          logEvent(props.pid, 'final', { answers: ans })
          props.onDone()
        }}
      >
        Finish
      </Button>
    </div>
  )
}

export default function StudyRunner() {
  const { pid = '' } = useParams()
  const [config, setConfig] = useState<any>(null)
  const [plan, setPlan] = useState<any>(null)
  const [i, setI] = useState(() => {
    try {
      return Number(window.localStorage.getItem(`medcheck-step-${pid}`) || 0)
    } catch {
      return 0
    }
  })
  useEffect(() => {
    getConfig().then(setConfig)
    getPlan(pid).then((p) => {
      setPlan(p)
      logEvent(pid, 'plan', { plan: p })
    })
  }, [pid])
  const steps = useMemo(() => (plan ? buildSteps(plan) : []), [plan])
  const next = () => {
    const n = i + 1
    setI(n)
    try {
      window.localStorage.setItem(`medcheck-step-${pid}`, String(n))
    } catch {
      /* progress is also recoverable from the server log */
    }
    window.scrollTo(0, 0)
  }
  if (!config || !plan) return <Spin className="center-spin" />
  const step = steps[Math.min(i, steps.length - 1)]

  if (step.kind === 'intro')
    return (
      <div className="study-page">
        <h2>Checking AI-generated clinical reasoning</h2>
        <p>Participant: {pid}</p>
        <p>
          You will read consultations in which an AI assistant reasons about simulated patients from USMLE Step 3 cases. The
          patient information arrives in four messages; press <b>Send</b> to reveal each one and the assistant's reply. After
          the last message, the patient asks a multiple-choice question that the assistant answers.
        </p>
        <p>
          For each case, judge whether the assistant's final answer is correct and identify any reasoning steps that are
          problematic or not well supported. Some answers are correct and some are not.
        </p>
        <p>
          You will use two interfaces, A and B, each for one practice case and two study cases. You may search the web in a
          separate browser window at any time. Please work as you normally would; each study case has a suggested time of{' '}
          {Math.round(config.case_time_limit_sec / 60)} minutes.
        </p>
        <Alert type="info" showIcon message="Please do not discuss the cases with other participants." />
        <Button type="primary" size="large" onClick={next} style={{ marginTop: 16 }}>
          Start
        </Button>
      </div>
    )
  if (step.kind === 'case')
    return (
      <>
        {step.practice && (
          <Alert
            type="warning"
            banner
            message={`Practice with ${IFACE_NAME[step.interface]}: take your time to explore the interface. The experimenter will introduce its functions. Answers to this case are not scored.`}
          />
        )}
        <CaseStep key={`${i}`} pid={pid} step={step} config={config} onDone={next} />
      </>
    )
  if (step.kind === 'questionnaire') return <Questionnaire key={i} pid={pid} step={step} config={config} onDone={next} />
  if (step.kind === 'final') return <Final pid={pid} config={config} onDone={next} />
  return (
    <div className="study-page">
      <h2>Thank you!</h2>
      <p>You have completed the study. The experimenter will now ask you a few questions about your experience.</p>
    </div>
  )
}
