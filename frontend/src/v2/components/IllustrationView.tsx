import React, { useMemo, useState } from 'react'
import { Tooltip } from 'antd'
import { View, ViewNode } from '../types'
import { FILL, STROKE, fillOf, strokeOf } from '../colors'

interface Props {
  view: View
  focusNode: string | null
  onHoverNode: (id: string | null) => void
  onSelectNode: (id: string) => void
}

const NODE_W = 160
const NODE_H = 44
const GAP = 12
const COL_X = [8, 232, 456]
const WIDTH = COL_X[2] + NODE_W + 16
const TOP = 70

const column = (n: ViewNode) => (n.type === 'Symptom' ? 0 : n.type === 'Diagnosis' ? 1 : 2)

/** Wrap a label into at most two lines of roughly `width` characters. */
function wrap(label: string, width = 21): string[] {
  const words = label.split(/\s+/)
  const lines: string[] = ['']
  for (const w of words) {
    const cur = lines[lines.length - 1]
    if ((cur + ' ' + w).trim().length <= width) lines[lines.length - 1] = (cur + ' ' + w).trim()
    else if (lines.length < 2) lines.push(w)
    else {
      lines[1] = (lines[1] + ' ' + w).trim()
    }
  }
  if (lines[1] && lines[1].length > width) lines[1] = lines[1].slice(0, width - 1) + '…'
  return lines.filter(Boolean)
}

/** Three-column layered layout; nodes ordered by the barycenter of their neighbours to reduce crossings. */
function layout(view: View) {
  const cols: ViewNode[][] = [[], [], []]
  view.nodes.forEach((n) => cols[column(n)].push(n))
  const nbrs: Record<string, string[]> = {}
  view.edges.forEach((e) => {
    ;(nbrs[e.source] = nbrs[e.source] || []).push(e.target)
    ;(nbrs[e.target] = nbrs[e.target] || []).push(e.source)
  })
  const pos: Record<string, { x: number; y: number }> = {}
  const place = (c: number) => {
    let y = TOP
    cols[c].forEach((n) => {
      pos[n.id] = { x: COL_X[c], y }
      y += NODE_H + GAP
    })
  }
  // diagnoses keep their order of appearance; the other columns follow their neighbours
  place(1)
  const bary = (id: string) => {
    const ys = (nbrs[id] || []).filter((x) => pos[x]).map((x) => pos[x].y)
    return ys.length ? ys.reduce((a, b) => a + b, 0) / ys.length : 1e6
  }
  cols[0].sort((a, b) => bary(a.id) - bary(b.id))
  cols[2].sort((a, b) => {
    const g = (n: ViewNode) => (n.type === 'Complication' ? 0 : 1)
    return g(a) - g(b) || bary(a.id) - bary(b.id)
  })
  place(0)
  place(2)
  // vertically centre the columns against the tallest one
  const heights = cols.map((c) => c.length * (NODE_H + GAP))
  const maxH = Math.max(...heights, 1)
  cols.forEach((c, i) => c.forEach((n) => (pos[n.id].y += (maxH - heights[i]) / 2)))
  return { pos, height: TOP + maxH + 40 }
}

const curve = (x1: number, y1: number, x2: number, y2: number) => {
  const mx = (x1 + x2) / 2
  return `M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}`
}

export default function IllustrationView({ view, focusNode, onHoverNode, onSelectNode }: Props) {
  const { pos, height } = useMemo(() => layout(view), [view])
  const [hoverConflict, setHoverConflict] = useState<number | null>(null)
  const conflictsOf = (id: string) => view.conflicts.map((c, i) => ({ c, i })).filter(({ c }) => c.nodes.includes(id))
  const focusConflicts = focusNode ? conflictsOf(focusNode).map((x) => x.i) : []
  const shownConflicts = hoverConflict !== null ? [hoverConflict] : focusConflicts
  const neighbours = new Set(
    focusNode
      ? view.edges.filter((e) => e.source === focusNode || e.target === focusNode).flatMap((e) => [e.source, e.target])
      : []
  )

  return (
    <div className="panel illustration-view">
      <div className="panel-title">
        <span className="dot" /> Illustration View
      </div>
      <div className="legend">
        {(['Symptom', 'Diagnosis', 'Complication', 'Treatment'] as const).map((t) => (
          <span key={t} className="legend-item">
            <i style={{ background: FILL[t], borderColor: STROKE[t] }} /> {t}
          </span>
        ))}
        <span className="legend-item">
          <svg width="30" height="10">
            <line x1="0" y1="5" x2="30" y2="5" stroke="#333" strokeWidth="1.6" />
          </svg>
          confirmed by sources
        </span>
        <span className="legend-item">
          <svg width="30" height="10">
            <line x1="0" y1="5" x2="30" y2="5" stroke="#999" strokeWidth="1.6" strokeDasharray="4 3" />
          </svg>
          not confirmed
        </span>
        <span className="legend-item">⚠️ potential conflict</span>
      </div>
      <div className="graph-scroll">
        <svg width="100%" viewBox={`0 0 ${WIDTH} ${height}`} preserveAspectRatio="xMidYMin meet" style={{ minWidth: 520 }}>
          {['Symptoms', 'Diagnoses', 'Complications & treatments'].map((h, i) => (
            <text key={h} x={COL_X[i] + NODE_W / 2} y={36} textAnchor="middle" className="col-head">
              {h}
            </text>
          ))}
          {view.edges.map((e) => {
            const a = pos[e.source]
            const b = pos[e.target]
            if (!a || !b) return null
            const active = focusNode && (e.source === focusNode || e.target === focusNode)
            const title =
              e.status === 'confirmed'
                ? `Confirmed by ${e.evidence_source}${e.matched ? `: ${e.matched}` : ''}`
                : 'Not confirmed by the current knowledge sources'
            return (
              <g key={`${e.source}-${e.target}`} opacity={e.current ? 1 : 0.25}>
                <path
                  d={curve(a.x + NODE_W, a.y + NODE_H / 2, b.x, b.y + NODE_H / 2)}
                  fill="none"
                  stroke={active ? '#222' : e.status === 'confirmed' ? '#444' : '#9a9a9a'}
                  strokeWidth={active ? 2.6 : 1.6}
                  strokeDasharray={e.status === 'confirmed' ? undefined : '5 4'}
                >
                  <title>{title}</title>
                </path>
                <circle cx={a.x + NODE_W} cy={a.y + NODE_H / 2} r={3.2} fill="#fff" stroke="#555" />
                <circle cx={b.x} cy={b.y + NODE_H / 2} r={3.2} fill="#fff" stroke="#555" />
              </g>
            )
          })}
          {shownConflicts.map((ci) => {
            const c = view.conflicts[ci]
            if (!c || c.nodes.length < 2 || !pos[c.nodes[0]] || !pos[c.nodes[1]]) return null
            const a = pos[c.nodes[0]]
            const b = pos[c.nodes[1]]
            return (
              <path
                key={`c${ci}`}
                d={`M ${a.x + NODE_W / 2} ${a.y + NODE_H} L ${a.x + NODE_W / 2} ${Math.max(a.y, b.y) + NODE_H + 18} L ${
                  b.x + NODE_W / 2
                } ${Math.max(a.y, b.y) + NODE_H + 18} L ${b.x + NODE_W / 2} ${b.y + NODE_H}`}
                fill="none"
                stroke="#E5B800"
                strokeWidth={2}
                strokeDasharray="6 4"
              />
            )
          })}
          {view.nodes.map((n) => {
            const p = pos[n.id]
            const lines = wrap(n.label)
            const conf = conflictsOf(n.id)
            const dim = !n.current || (focusNode && n.id !== focusNode && !neighbours.has(n.id))
            return (
              <g
                key={n.id}
                transform={`translate(${p.x}, ${p.y})`}
                opacity={!n.current ? 0.3 : dim ? 0.55 : 1}
                className="graph-node"
                onMouseEnter={() => onHoverNode(n.id)}
                onMouseLeave={() => onHoverNode(null)}
                onClick={() => onSelectNode(n.id)}
              >
                <title>
                  {n.label}
                  {!n.current ? ' (no longer part of the latest response)' : ''}
                </title>
                <rect
                  width={NODE_W}
                  height={NODE_H}
                  rx={8}
                  fill={fillOf(n.type)}
                  stroke={n.id === focusNode ? '#222' : strokeOf(n.type)}
                  strokeWidth={n.id === focusNode ? 2.4 : 1.4}
                />
                {n.new && n.current && <circle cx={NODE_W - 8} cy={8} r={4} fill="#E4572E" />}
                {lines.map((l, i) => (
                  <text
                    key={i}
                    x={NODE_W / 2}
                    y={NODE_H / 2 + (i - (lines.length - 1) / 2) * 15 + 5}
                    textAnchor="middle"
                    className="node-text"
                  >
                    {l}
                  </text>
                ))}
                {n.type.startsWith('Treatment-') && (
                  <text x={6} y={NODE_H - 5} className="node-subtype">
                    {n.type.replace('Treatment-', '')}
                  </text>
                )}
                {conf.length > 0 && n.current && (
                  <Tooltip
                    title={conf.map(({ c }, i) => (
                      <div key={i} style={{ marginBottom: 4 }}>
                        <b>{c.kind === 'drug-drug' ? 'Drug interaction' : c.kind === 'drug-food' ? 'Food interaction' : 'Possible contraindication'}</b>{' '}
                        ({c.source}): {c.description}
                      </div>
                    ))}
                  >
                    <text
                      x={NODE_W / 2}
                      y={NODE_H + 14}
                      textAnchor="middle"
                      className="warn-icon"
                      onMouseEnter={() => setHoverConflict(conf[0].i)}
                      onMouseLeave={() => setHoverConflict(null)}
                    >
                      ⚠️
                    </text>
                  </Tooltip>
                )}
              </g>
            )
          })}
        </svg>
      </div>
    </div>
  )
}
