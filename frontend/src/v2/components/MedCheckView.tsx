import React, { useEffect, useMemo, useRef, useState } from 'react'
import { CaseMaterial, LogFn, NodeType } from '../types'
import ChatView from './ChatView'
import IllustrationView from './IllustrationView'
import ReferenceView from './ReferenceView'

interface Props {
  material: CaseMaterial
  revealed: number
  onReveal: () => void
  log: LogFn
}

/** MedCheck: coordinated Chat, Illustration and Reference views over a (replayed) consultation. */
export default function MedCheckView({ material, revealed, onReveal, log }: Props) {
  const [hovered, setHovered] = useState<string | null>(null)
  const [selected, setSelected] = useState<string | null>(null)
  const [tagged, setTagged] = useState<Set<string>>(new Set())
  const hoverTimer = useRef<number | null>(null)

  const view = material.views[Math.max(0, revealed - 1)]
  const highlightNodes = useMemo(() => {
    const out: Record<string, NodeType> = {}
    if (revealed > 0) view.nodes.forEach((n) => (out[n.id] = n.type))
    return out
  }, [view, revealed])

  useEffect(() => {
    setSelected(null)
  }, [material.key])

  const onHover = (id: string | null) => {
    setHovered(id)
    if (hoverTimer.current) window.clearTimeout(hoverTimer.current)
    if (id) hoverTimer.current = window.setTimeout(() => log('node_hover', { node: id }), 600)
  }
  const onSelect = (id: string | null) => {
    setSelected(id)
    if (id) log('node_select', { node: id })
  }
  const toggleTag = (id: string) => {
    const t = new Set(tagged)
    if (t.has(id)) t.delete(id)
    else t.add(id)
    setTagged(t)
    log('node_tag', { node: id, tagged: t.has(id) })
  }
  const focus = hovered || selected

  return (
    <div className="medcheck-layout">
      <ChatView
        material={material}
        revealed={revealed}
        onReveal={onReveal}
        highlightNodes={highlightNodes}
        focusNode={focus}
        onHoverNode={onHover}
        onSelectNode={onSelect}
      />
      {revealed > 0 ? (
        <>
          <IllustrationView view={view} focusNode={focus} onHoverNode={onHover} onSelectNode={onSelect} />
          <ReferenceView
            material={material}
            view={view}
            focusNode={focus}
            selected={selected}
            onSelectNode={onSelect}
            onHoverNode={onHover}
            tagged={tagged}
            onToggleTag={toggleTag}
            log={log}
          />
        </>
      ) : (
        <div className="panel empty-hint">Send the first piece of case information to start the consultation.</div>
      )}
    </div>
  )
}
