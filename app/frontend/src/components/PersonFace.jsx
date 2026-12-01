// A round face for a person: their photo, or their first initial in the
// display serif on a soft tint picked from the name (the same name always
// gets the same tint). A green dot only while they are here now; nobody gets
// a red "offline" dot (module redesign, 2026-11-30: Family + People).

const TINTS = [
  'bg-orange-500/15 text-orange-600 dark:text-orange-400',
  'bg-sky-100 text-sky-900 dark:bg-sky-400/15 dark:text-sky-200',
  'bg-lime-100 text-lime-900 dark:bg-lime-400/15 dark:text-lime-200',
  'bg-rose-100 text-rose-900 dark:bg-rose-400/15 dark:text-rose-200',
  'bg-charcoal-100 text-charcoal-700 dark:bg-charcoal-800 dark:text-charcoal-200',
]

const SIZES = {
  lg: { box: 'w-[52px] h-[52px] text-xl', dot: 'w-3 h-3 right-px bottom-px' },
  md: { box: 'w-10 h-10 text-base', dot: 'w-[11px] h-[11px] right-0 bottom-0' },
}

export function tintFor(name) {
  let h = 0
  for (const ch of name || '') h = (h * 31 + ch.charCodeAt(0)) >>> 0
  return TINTS[h % TINTS.length]
}

export default function PersonFace({ name, size = 'md', online = false, photoUrl = null, title }) {
  const s = SIZES[size] || SIZES.md
  const letter = ((name || '?').trim()[0] || '?').toUpperCase()
  return (
    <span className="relative inline-flex shrink-0" title={title}>
      {photoUrl ? (
        <img src={photoUrl} alt="" className={`${s.box} rounded-full object-cover`} />
      ) : (
        <span className={`${s.box} ${tintFor(name)} rounded-full inline-flex items-center justify-center font-display font-semibold`} aria-hidden="true">
          {letter}
        </span>
      )}
      {online && (
        <span className={`absolute ${s.dot} rounded-full bg-green-600 border-2 border-page pointer-events-none`} aria-label="Here now" />
      )}
    </span>
  )
}
