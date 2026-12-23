import type { ReactElement } from 'react'
import { useLibrary } from '../store/library'
import { useProject } from '../store/project'
import { useRuns, waiting } from '../store/run'
import { useUi } from '../store/ui'
import { Icon, IconButton } from '../ui/Icon'
import { Composer } from './Composer'
import { Thread } from './Thread'

export function Panel(): ReactElement {
  const live = useRuns((s) => s.live)
  const doing = useRuns((s) => s.doing)
  const drawing = useRuns((s) => Object.keys(s.drawing).join(', '))
  const asking = useRuns((s) => waiting(s.runs.find((r) => r.id === s.live)) !== null)
  const start = useRuns((s) => s.start)
  const say = useRuns((s) => s.say)
  const stop = useRuns((s) => s.stop)
  const screens = useProject((s) => s.project?.screens)
  const model = useLibrary((s) => s.models?.chosen ?? '')
  const { selected, select, pointed, unpoint, pointing, setPointing, draft, setDraft } = useUi()
  const screen = screens?.find((s) => s.id === selected)

  async function send(text: string, pictures: string[]): Promise<boolean> {
    if (live && !pictures.length) {
      await say(text)
      return true
    }
    if (live) {
      useUi.getState().toast('Pictures can go along once the agent is done. Your words can go now.')
      return false
    }
    const about = pointed && screens?.find((s) => s.id === pointed.screen)
    const sent = await start({
      prompt: text,
      model,
      pictures,
      screen: screen?.name,
      pointed: about ? { screen: about.name, html: pointed.element.html, text: pointed.element.text } : null,
    })
    if (sent) setPointing(false)
    return sent
  }

  return (
    <aside className="panel" aria-label="The agent">
      <Thread />
      <div className="panel-foot">
        {live && (
          <div className="doing" role="status">
            {!asking && (
              <svg className="needle" aria-hidden="true">
                <path d="M2 6h30" />
              </svg>
            )}
            <span>{asking ? 'Waiting for you' : drawing ? `Drawing ${drawing}` : doing || 'Working'}</span>
          </div>
        )}
        <Composer
          value={draft}
          onChange={setDraft}
          label="Ask for a change"
          placeholder={live ? 'Say something while it works…' : pointed ? 'What should happen to this?' : screen ? `What should change on ${screen.name}?` : 'What should change, or what should be added?'}
          busy={Boolean(live)}
          onStop={() => void stop()}
          onSend={send}
          about={
            (screen || pointed) && !live ? (
              <div className="chips">
                {screen && (
                  <span className="chip">
                    <span>{screen.name}</span>
                    <button type="button" aria-label="Not only this screen" onClick={() => select(null)}>
                      <Icon name="close" size={12} />
                    </button>
                  </span>
                )}
                {pointed && (
                  <span className="chip">
                    <Icon name="point" size={12} />
                    <span>{pointed.element.text.slice(0, 40) || pointed.element.tag}</span>
                    <button type="button" aria-label="Not this part" onClick={unpoint}>
                      <Icon name="close" size={12} />
                    </button>
                  </span>
                )}
              </div>
            ) : undefined
          }
          tools={
            <IconButton icon="point" className="you" label="Point at something" aria-pressed={pointing} disabled={!screens?.length} onClick={() => setPointing(!pointing)} />
          }
        />
      </div>
    </aside>
  )
}
