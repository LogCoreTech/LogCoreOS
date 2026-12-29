// A note and one-tap tags for a feed (the finish sheet, "a feed that already happened", and the edit form).
export const FEED_TAGS = [['sleepy', 'Sleepy'], ['took_poorly', 'Took poorly'], ['spit_up', 'Spit up'], ['good_feed', 'Good feed']]
export const tagLabel = k => (FEED_TAGS.find(t => t[0] === k) || [k, k])[1]

export function FeedNotes({ note, tags, onNote, onTags, cls }) {
  const on = tags || []
  const flip = k => onTags(on.includes(k) ? on.filter(x => x !== k) : [...on, k])
  const off = cls ? cls.off : 'bg-charcoal-200 dark:bg-charcoal-700'
  const act = cls ? cls.on : 'bg-orange-500 text-on-accent'
  return (
    <div data-testid="feed-notes" className="mt-3 scroll-mb-44 min-[900px]:scroll-mb-4">
      <div className="text-xs tracking-widest uppercase text-charcoal-500 mb-1">Note (optional)</div>
      <div className="grid grid-cols-2 gap-2">
        {FEED_TAGS.map(([k, l]) => (
          <button key={k} type="button" data-testid={`tag-${k}`} aria-pressed={on.includes(k)} onClick={() => flip(k)}
            className={`min-h-[44px] rounded-xl px-2 text-sm font-semibold active:scale-[0.97] ${on.includes(k) ? act : off}`}>{l}</button>
        ))}
      </div>
      <input aria-label="Feed note" data-testid="feed-note" value={note || ''} onChange={e => onNote(e.target.value)} maxLength={300}
        placeholder="Anything else, e.g. fell asleep at 10 ml"
        className="mt-2 w-full min-w-0 rounded-xl border border-charcoal-300 dark:border-charcoal-700 bg-transparent px-2.5 py-2 min-h-[52px] text-base" />
    </div>
  )
}

// the small line under a history row: tags, the note, and the auto-stop mark
export function FeedExtras({ e }) {
  const tags = e.tags || []
  if (!tags.length && !e.note && !e.auto_stopped) return null
  return (
    <span data-testid="feed-extras" className="block text-xs text-charcoal-500">
      {e.auto_stopped && <span data-testid="auto-stopped" className="mr-1 rounded bg-amber-100 dark:bg-amber-900 text-amber-900 dark:text-amber-100 px-1.5 py-0.5 font-semibold">stopped automatically · edit the end time</span>}
      {tags.map(k => <span key={k} className="mr-1 rounded bg-charcoal-200 dark:bg-charcoal-700 px-1.5 py-0.5 font-semibold">{tagLabel(k)}</span>)}
      {e.note && <span>“{e.note}”</span>}
    </span>
  )
}
