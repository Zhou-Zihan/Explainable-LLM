import React, { useEffect, useMemo, useRef } from 'react'
import { Button } from 'antd'
import { SendOutlined } from '@ant-design/icons'
import { CaseMaterial, NodeType, Span } from '../types'
import { hlOf, strokeOf } from '../colors'

interface Props {
  material: CaseMaterial
  revealed: number
  onReveal: () => void
  /** node id -> type, for the nodes whose text should be highlighted (current view); empty for the baseline */
  highlightNodes?: Record<string, NodeType>
  focusNode?: string | null
  onHoverNode?: (id: string | null) => void
  onSelectNode?: (id: string) => void
}

interface Mark {
  start: number
  end: number
  node: string
  type: NodeType
}

/** Light Markdown cleanup that keeps the text otherwise intact (headings and bold markers are dropped). */
const clean = (s: string) => s.replace(/\*\*/g, '').replace(/^#{1,6}\s*/gm, '')

/** Render text with highlighted spans; overlapping spans keep the first (longest) one. */
function HighlightedText(props: {
  text: string
  marks: Mark[]
  focusNode?: string | null
  onHoverNode?: (id: string | null) => void
  onSelectNode?: (id: string) => void
}) {
  const { text, marks, focusNode, onHoverNode, onSelectNode } = props
  const chosen: Mark[] = []
  ;[...marks]
    .sort((a, b) => (focusNode && (a.node === focusNode) !== (b.node === focusNode) ? (a.node === focusNode ? -1 : 1) : b.end - b.start - (a.end - a.start)))
    .forEach((m) => {
      if (!chosen.some((c) => m.start < c.end && m.end > c.start)) chosen.push(m)
    })
  chosen.sort((a, b) => a.start - b.start)
  const parts: React.ReactNode[] = []
  let pos = 0
  chosen.forEach((m, i) => {
    if (m.start > pos) parts.push(<span key={`t${i}`}>{clean(text.slice(pos, m.start))}</span>)
    const focused = focusNode === m.node
    parts.push(
      <mark
        key={`m${i}`}
        className={focused ? 'hl hl-focus' : 'hl'}
        style={{
          background: hlOf(m.type),
          boxShadow: focused ? `0 0 0 2px ${strokeOf(m.type)}` : undefined
        }}
        onMouseEnter={() => onHoverNode?.(m.node)}
        onMouseLeave={() => onHoverNode?.(null)}
        onClick={() => onSelectNode?.(m.node)}
      >
        {clean(text.slice(m.start, m.end))}
      </mark>
    )
    pos = m.end
  })
  if (pos < text.length) parts.push(<span key="end">{clean(text.slice(pos))}</span>)
  return <>{parts}</>
}

export default function ChatView(props: Props) {
  const { material, revealed, onReveal, highlightNodes, focusNode, onHoverNode, onSelectNode } = props
  const bottom = useRef<HTMLDivElement>(null)
  const focusRef = useRef<HTMLDivElement>(null)

  const marksFor = useMemo(() => {
    const out: Record<string, Mark[]> = {}
    if (!highlightNodes) return out
    Object.entries(highlightNodes).forEach(([id, type]) => {
      ;(material.highlights[id] || []).forEach((s: Span) => {
        const k = `${s.turn}-${s.role}`
        ;(out[k] = out[k] || []).push({ start: s.start, end: s.end, node: id, type })
      })
    })
    return out
  }, [material, highlightNodes])

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [revealed])

  useEffect(() => {
    if (!focusNode) return
    const el = document.querySelector('.chat-view .hl-focus')
    el?.scrollIntoView({ behavior: 'smooth', block: 'nearest' })
  }, [focusNode])

  const next = material.turns[revealed]
  return (
    <div className="panel chat-view">
      <div className="chat-scroll">
        <div className="msg msg-assistant">
          <div className="avatar avatar-ai">AI</div>
          <div className="bubble">
            As your medical assistant, I will provide consultation and advice based on the information you share. Please
            consider my recommendations carefully before making any decisions.
          </div>
        </div>
        {material.turns.slice(0, revealed).map((t, i) => (
          <React.Fragment key={i}>
            <div className="msg msg-user">
              <div className="bubble">
                <HighlightedText
                  text={t.user}
                  marks={marksFor[`${i}-user`] || []}
                  focusNode={focusNode}
                  onHoverNode={onHoverNode}
                  onSelectNode={onSelectNode}
                />
              </div>
              <div className="avatar avatar-user">P</div>
            </div>
            <div className="msg msg-assistant">
              <div className="avatar avatar-ai">AI</div>
              <div className="bubble">
                <HighlightedText
                  text={t.assistant}
                  marks={marksFor[`${i}-assistant`] || []}
                  focusNode={focusNode}
                  onHoverNode={onHoverNode}
                  onSelectNode={onSelectNode}
                />
              </div>
            </div>
          </React.Fragment>
        ))}
        <div ref={bottom} />
        <div ref={focusRef} />
      </div>
      <div className="next-info">
        {next ? (
          <>
            <div className="next-label">
              Next case information ({revealed + 1} of {material.turns.length})
            </div>
            <div className="next-text">{next.user}</div>
            <Button type="primary" icon={<SendOutlined />} onClick={onReveal} className="send-btn">
              Send
            </Button>
          </>
        ) : (
          <div className="next-label">All case information has been provided.</div>
        )}
      </div>
    </div>
  )
}
