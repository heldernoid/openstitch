import type { ReactElement, ReactNode } from 'react'
import { useEffect, useRef, useState } from 'react'
import { attach, fileUrl } from '../lib/api'
import { SketchPad } from '../canvas/SketchPad'
import { attempt } from '../store/ui'
import { Icon, IconButton } from '../ui/Icon'
import { ModelPicker } from './ModelPicker'

interface ComposerProps {
  value: string
  onChange: (value: string) => void
  onSend: (text: string, pictures: string[]) => Promise<boolean>
  placeholder: string
  label: string
  /** What goes above the words: what's pointed at, which screen it's about. */
  about?: ReactNode
  /** What goes under the words, next to the pictures. */
  options?: ReactNode
  tools?: ReactNode
  send?: string
  busy?: boolean
  onStop?: () => void
  autoFocus?: boolean
}

export function Composer(props: ComposerProps): ReactElement {
  const { value, onChange, onSend, placeholder, label, about, options, tools, send, busy, onStop, autoFocus } = props
  const [pictures, setPictures] = useState<string[]>([])
  const [sending, setSending] = useState(false)
  const [sketching, setSketching] = useState(false)
  const words = useRef<HTMLTextAreaElement>(null)
  const files = useRef<HTMLInputElement>(null)

  useEffect(() => {
    const box = words.current
    if (!box) return
    box.style.height = 'auto'
    box.style.height = `${box.scrollHeight}px`
  }, [value])

  async function add(picture: Blob) {
    const kept = await attempt(attach(picture))
    if (kept) setPictures((p) => [...p, kept.name].slice(-4))
  }

  async function go() {
    const text = value.trim()
    if (sending || (!text && !pictures.length)) return
    setSending(true)
    const sent = await onSend(text || 'Make this.', pictures)
    setSending(false)
    if (!sent) return
    onChange('')
    setPictures([])
  }

  const empty = !value.trim() && !pictures.length
  return (
    <div
      className="composer"
      onDragOver={(e) => e.preventDefault()}
      onDrop={(e) => {
        e.preventDefault()
        for (const file of e.dataTransfer.files) void add(file)
      }}
    >
      {about}
      <textarea
        ref={words}
        value={value}
        rows={1}
        autoFocus={autoFocus}
        aria-label={label}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
        onPaste={(e) => {
          const pasted = [...e.clipboardData.files].filter((f) => f.type.startsWith('image/'))
          if (!pasted.length) return
          e.preventDefault()
          pasted.forEach((f) => void add(f))
        }}
        onKeyDown={(e) => {
          if (e.key !== 'Enter' || e.shiftKey || e.nativeEvent.isComposing) return
          e.preventDefault()
          void go()
        }}
      />
      {pictures.length > 0 && (
        <div className="pics">
          {pictures.map((name) => (
            <span className="pic" key={name}>
              <img src={fileUrl(name)} alt="Your picture" />
              <button type="button" aria-label="Take this picture out" onClick={() => setPictures(pictures.filter((p) => p !== name))}>
                <Icon name="close" size={12} />
              </button>
            </span>
          ))}
        </div>
      )}
      {options}
      <div className="composer-row">
        <input
          ref={files}
          type="file"
          accept="image/*"
          multiple
          hidden
          onChange={(e) => {
            for (const file of e.target.files ?? []) void add(file)
            e.target.value = ''
          }}
        />
        <IconButton icon="clip" label="Add a picture" onClick={() => files.current?.click()} />
        <IconButton icon="sketch" label="Sketch it" onClick={() => setSketching(true)} />
        {tools}
        <span className="room" />
        <ModelPicker />
        {busy && empty ? (
          <button type="button" className="send" aria-label="Stop" title="Stop" onClick={onStop}>
            <Icon name="stop" />
          </button>
        ) : (
          <button
            type="button"
            className={`send ${send ? 'wide' : ''}`}
            aria-label={send ?? 'Send'}
            disabled={empty || sending}
            onClick={() => void go()}
          >
            {send}
            <Icon name="send" />
          </button>
        )}
      </div>
      {sketching && (
        <SketchPad
          onClose={() => setSketching(false)}
          onDone={(picture) => {
            setSketching(false)
            void add(picture)
          }}
        />
      )}
    </div>
  )
}
