import React from 'react'
import { CaseMaterial } from '../types'
import ChatView from './ChatView'

/** Baseline: the same consultation in a plain chat window, without structure, highlights or evidence. */
export default function BaselineView(props: { material: CaseMaterial; revealed: number; onReveal: () => void }) {
  return (
    <div className="baseline-layout">
      <ChatView material={props.material} revealed={props.revealed} onReveal={props.onReveal} />
    </div>
  )
}
