import { useEffect, useRef } from 'react'
import ReactDOM from 'react-dom'
import {
  X, XCircle, Pin, PinOff, ChevronRight, ChevronLeft,
  Pencil, Copy, FolderOpen, Trash2,
} from 'lucide-react'

interface TabContextMenuProps {
  path: string
  x: number
  y: number
  isPinned: boolean
  onClose: () => void           // dismiss menu
  onCloseTab: () => void
  onCloseOthers: () => void
  onCloseToRight: () => void
  onCloseToLeft: () => void
  onCloseAll: () => void
  onPin: () => void
  onRename: () => void
  onCopyPath: () => void
  onRevealInFinder: () => void
  onDeleteFile: () => void
}

export default function TabContextMenu({
  x, y, isPinned,
  onClose, onCloseTab, onCloseOthers, onCloseToRight, onCloseToLeft, onCloseAll,
  onPin, onRename, onCopyPath, onRevealInFinder, onDeleteFile,
}: TabContextMenuProps) {
  const ref = useRef<HTMLDivElement>(null)

  // Dismiss on outside click or Escape
  useEffect(() => {
    const handleDown = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) onClose()
    }
    const handleKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    document.addEventListener('mousedown', handleDown)
    document.addEventListener('keydown', handleKey)
    return () => {
      document.removeEventListener('mousedown', handleDown)
      document.removeEventListener('keydown', handleKey)
    }
  }, [onClose])

  // Keep menu inside viewport
  const menuW = 220
  const menuH = 340
  const left = Math.min(x, window.innerWidth - menuW - 8)
  const top  = Math.min(y, window.innerHeight - menuH - 8)

  const Item = ({
    icon, label, action, danger = false, disabled = false,
  }: { icon: React.ReactNode; label: string; action: () => void; danger?: boolean; disabled?: boolean }) => (
    <button
      disabled={disabled}
      onClick={() => { action(); onClose() }}
      className="flex items-center gap-2.5 w-full px-3 py-1.5 text-xs text-left transition-colors rounded"
      style={{
        color: danger ? 'var(--color-red, #f87171)' : disabled ? 'var(--fg-subtle)' : 'var(--fg)',
        background: 'transparent',
        cursor: disabled ? 'default' : 'pointer',
        opacity: disabled ? 0.5 : 1,
      }}
      onMouseEnter={e => {
        if (!disabled) (e.currentTarget as HTMLElement).style.background = 'var(--bg-hover)'
      }}
      onMouseLeave={e => {
        (e.currentTarget as HTMLElement).style.background = 'transparent'
      }}
    >
      <span style={{ color: danger ? 'var(--color-red, #f87171)' : 'var(--fg-subtle)', flexShrink: 0 }}>{icon}</span>
      {label}
    </button>
  )

  const Sep = () => (
    <div style={{ height: 1, background: 'var(--border)', margin: '4px 8px' }} />
  )

  return ReactDOM.createPortal(
    <div
      ref={ref}
      style={{
        position: 'fixed',
        left,
        top,
        zIndex: 9999,
        width: menuW,
        background: 'var(--bg-panel)',
        border: '1px solid var(--border)',
        borderRadius: 8,
        padding: '4px',
        boxShadow: '0 8px 32px rgba(0,0,0,0.35)',
      }}
      onContextMenu={e => e.preventDefault()}
    >
      <Item icon={<X size={13} />}            label="Close"             action={onCloseTab} />
      <Item icon={<XCircle size={13} />}      label="Close Others"      action={onCloseOthers} />
      <Item icon={<ChevronRight size={13} />} label="Close to the Right" action={onCloseToRight} />
      <Item icon={<ChevronLeft size={13} />}  label="Close to the Left"  action={onCloseToLeft} />
      <Item icon={<XCircle size={13} />}      label="Close All"          action={onCloseAll} />
      <Sep />
      <Item
        icon={isPinned ? <PinOff size={13} /> : <Pin size={13} />}
        label={isPinned ? 'Unpin' : 'Pin'}
        action={onPin}
      />
      <Sep />
      <Item icon={<Pencil size={13} />}       label="Rename…"            action={onRename} />
      <Item icon={<Copy size={13} />}         label="Copy Path"          action={onCopyPath} />
      <Item icon={<FolderOpen size={13} />}   label="Reveal in Finder"   action={onRevealInFinder} />
      <Sep />
      <Item icon={<Trash2 size={13} />}       label="Delete File"        action={onDeleteFile} danger />
    </div>,
    document.body,
  )
}
