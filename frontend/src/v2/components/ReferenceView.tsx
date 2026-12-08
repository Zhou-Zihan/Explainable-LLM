import React, { useEffect, useRef, useState } from 'react'
import { Tag } from 'antd'
import { CaretDownOutlined, CaretRightOutlined, StarFilled, StarOutlined } from '@ant-design/icons'
import { CaseMaterial, Conflict, Evidence, LogFn, View, ViewNode } from '../types'
import { TYPE_GROUP, fillOf, strokeOf, typeLabel } from '../colors'

interface Props {
  material: CaseMaterial
  view: View
  focusNode: string | null
  selected: string | null
  onSelectNode: (id: string | null) => void
  onHoverNode: (id: string | null) => void
  tagged: Set<string>
  onToggleTag: (id: string) => void
  log: LogFn
}

const ORDER = ['Symptom', 'Diagnosis', 'Complication', 'Treatment']
const RELATION_NAMES: Record<string, string> = {
  manifestation_of: 'manifestation of',
  has_manifestation: 'has manifestation',
  clinically_associated_with: 'clinically associated with',
  associated_with: 'associated with',
  may_be_treated_by: 'may be treated by',
  may_be_prevented_by: 'may be prevented by',
  may_cause: 'may cause',
  has_contraindicated_drug: 'contraindicated drugs',
  may_be_diagnosed_by: 'may be diagnosed by',
  may_treat: 'may treat',
  may_prevent: 'may prevent',
  contraindicated_with_disease: 'contraindicated with',
  has_mechanism_of_action: 'mechanism of action',
  has_physiologic_effect: 'physiologic effect',
  due_to: 'due to',
  cause_of: 'cause of',
  may_diagnose: 'may diagnose'
}

function Clamp({ text, lines = 4 }: { text: string; lines?: number }) {
  const [open, setOpen] = useState(false)
  if (!text) return <span className="muted">Not available</span>
  return (
    <span>
      <span className={open ? '' : 'clamp'} style={{ WebkitLineClamp: lines }}>
        {text}
      </span>
      {text.length > 240 && (
        <a className="more" onClick={() => setOpen(!open)}>
          {open ? ' less' : ' more'}
        </a>
      )}
    </span>
  )
}

function WebSection({ ev, onOpen }: { ev: Evidence; onOpen: () => void }) {
  const [open, setOpen] = useState(false)
  const web = ev.web
  if (!web || (!web.results.length && !web.answer_box && !web.knowledge_graph)) return null
  const domains = Array.from(new Set(web.results.map((r) => r.domain))).slice(0, 4)
  return (
    <div className="web-section">
      <div
        className="web-head"
        onClick={() => {
          if (!open) onOpen()
          setOpen(!open)
        }}
      >
        {open ? <CaretDownOutlined /> : <CaretRightOutlined />} <span className="src-tag src-web">Web</span>{' '}
        Supplementary search results{open ? '' : ` · ${domains.join(', ')}`}
      </div>
      {open && (
        <div className="web-body">
          <div className="muted small">Search: “{web.query}” (Serper Google Search). Sources vary in authority.</div>
          {web.answer_box && web.answer_box.text && <div className="web-item">{web.answer_box.text}</div>}
          {web.knowledge_graph && web.knowledge_graph.text && (
            <div className="web-item">
              <b>{web.knowledge_graph.title}</b>: {web.knowledge_graph.text}
            </div>
          )}
          {web.results.map((r, i) => (
            <div className="web-item" key={i}>
              <a href={r.link} target="_blank" rel="noreferrer">
                {r.title}
              </a>{' '}
              <span className="muted small">{r.domain}</span>
              <div>{r.snippet}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function CardBody({ ev, conflicts, labelOf }: { ev: Evidence; conflicts: Conflict[]; labelOf: (id: string) => string }) {
  const u = ev.umls
  const d = ev.drugbank
  const related = u ? Object.entries(u.related).filter(([, v]) => v.length) : []
  return (
    <div className="card-body">
      {conflicts.length > 0 && (
        <div className="conflict-box">
          {conflicts.map((c, i) => (
            <div key={i}>
              ⚠️ <b>{c.kind === 'drug-drug' ? 'Drug interaction' : c.kind === 'drug-food' ? 'Food interaction' : 'Possible contraindication'}</b>{' '}
              ({c.nodes.map(labelOf).join(' — ')}; {c.source}): {c.description}
            </div>
          ))}
        </div>
      )}
      {u ? (
        <>
          <div className="field">
            <b>UMLS concept:</b> {u.name} <span className="muted small">({u.cui})</span>
          </div>
          <div className="field">
            <b>Definition:</b> <Clamp text={u.definition} />
            {u.definition_source && <span className="muted small"> [{u.definition_source}]</span>}
          </div>
          {related.length > 0 && (
            <div className="field">
              <b>Related concepts:</b>
              {related.map(([lab, names]) => (
                <div key={lab} className="rel-row">
                  <span className="rel-label">{RELATION_NAMES[lab] || lab.replace(/_/g, ' ')}:</span>{' '}
                  {names.map((n) => (
                    <span key={n} className="chip">
                      {n}
                    </span>
                  ))}
                </div>
              ))}
            </div>
          )}
        </>
      ) : (
        <div className="field muted">No matching UMLS concept was found.</div>
      )}
      {ev.type === 'Treatment-Medication' && (
        <div className="drug-block">
          {d ? (
            <>
              <div className="field">
                <span className="src-tag">DrugBank v5.1.11</span> <b>{d.name}</b>
              </div>
              <div className="field">
                <b>Indication:</b> <Clamp text={d.indication} />
              </div>
              {ev.contraindications.length > 0 && (
                <div className="field contra">
                  <b>Contraindications &amp; cautions:</b>
                  {ev.contraindications.map((c, i) => (
                    <div key={i} className="small">
                      • {c.condition} <span className="muted">({c.level}; {c.source})</span>
                    </div>
                  ))}
                </div>
              )}
              <div className="field">
                <b>Toxicity &amp; adverse effects:</b> <Clamp text={d.toxicity} lines={3} />
              </div>
              <div className="field">
                <b>🍴 Food interactions:</b>{' '}
                {d.food_interactions.length ? d.food_interactions.join(' ') : <span className="muted">None recorded</span>}
              </div>
              <div className="field">
                <b>💊 Drug interactions</b> <span className="muted small">({d.n_drug_interactions} recorded; examples)</span>
                <table className="inter-table">
                  <tbody>
                    {d.sample_interactions.map((x, i) => (
                      <tr key={i}>
                        <td>{x.drug}</td>
                        <td>{x.description}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {d.products.length > 0 && (
                <div className="field small">
                  <b>Products:</b> {d.products.slice(0, 5).join('; ')}
                </div>
              )}
            </>
          ) : (
            <>
              <div className="field muted">No single DrugBank entry matches this element (it may name a drug class).</div>
              {ev.contraindications.length > 0 && (
                <div className="field contra">
                  <b>Contraindications &amp; cautions:</b>
                  {ev.contraindications.map((c, i) => (
                    <div key={i} className="small">
                      • {c.condition} <span className="muted">({c.level}; {c.source})</span>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
        </div>
      )}
    </div>
  )
}

export default function ReferenceView(props: Props) {
  const { material, view, focusNode, selected, onSelectNode, onHoverNode, tagged, onToggleTag, log } = props
  const scroller = useRef<HTMLDivElement>(null)
  const labelOf = (id: string) => view.nodes.find((n) => n.id === id)?.label || id

  const sorted = [...view.nodes].sort((a: ViewNode, b: ViewNode) => {
    if (a.id === selected) return -1
    if (b.id === selected) return 1
    if (a.current !== b.current) return a.current ? -1 : 1
    return ORDER.indexOf(TYPE_GROUP[a.type]) - ORDER.indexOf(TYPE_GROUP[b.type])
  })

  useEffect(() => {
    scroller.current?.scrollTo({ top: 0, behavior: 'smooth' })
  }, [selected])

  return (
    <div className="panel reference-view">
      <div className="panel-title">
        <span className="dot" /> Reference View
      </div>
      <div className="cards" ref={scroller}>
        {sorted.map((n) => {
          const ev = material.evidence[n.id]
          const open = n.id === selected
          const sources = ['UMLS']
          if (ev?.drugbank) sources.push('DrugBank')
          const conflicts = view.conflicts.filter((c) => c.nodes.includes(n.id))
          return (
            <div
              key={n.id}
              className={`ev-card ${open ? 'open' : ''} ${n.id === focusNode ? 'focus' : ''} ${n.current ? '' : 'stale'}`}
              style={{ borderLeftColor: strokeOf(n.type) }}
              onMouseEnter={() => onHoverNode(n.id)}
              onMouseLeave={() => onHoverNode(null)}
            >
              <div className="card-head" onClick={() => onSelectNode(open ? null : n.id)}>
                <span className="type-pill" style={{ background: fillOf(n.type), borderColor: strokeOf(n.type) }}>
                  {typeLabel(n.type)}
                </span>
                <span className="card-label">{n.label}</span>
                {sources.map((s) => (
                  <Tag key={s} className="src-tag">
                    {s}
                  </Tag>
                ))}
                {conflicts.length > 0 && <span title="Potential conflict">⚠️</span>}
                {!n.current && <span className="muted small"> (earlier)</span>}
                <span
                  className="tag-star"
                  onClick={(e) => {
                    e.stopPropagation()
                    onToggleTag(n.id)
                  }}
                  title="Tag for later review"
                >
                  {tagged.has(n.id) ? <StarFilled style={{ color: '#E5B800' }} /> : <StarOutlined />}
                </span>
                {open ? <CaretDownOutlined /> : <CaretRightOutlined />}
              </div>
              {open && ev && (
                <>
                  <CardBody ev={ev} conflicts={conflicts} labelOf={labelOf} />
                  <WebSection ev={ev} onOpen={() => log('web_expand', { node: n.id })} />
                </>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
