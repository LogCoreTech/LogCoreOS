export default function HomeFavouritesBlock({ data }) {
  const entities = data?.entities || []
  if (!entities.length) {
    return <p className="text-sm text-charcoal-500 dark:text-charcoal-400">No favourited devices.</p>
  }
  return (
    <div className="grid grid-cols-2 gap-2">
      {entities.map(e => (
        <div key={e.entity_id} className="p-2 min-w-0 rounded-[calc(var(--card-radius)*0.75)] border border-charcoal-200 dark:border-charcoal-800 bg-charcoal-50 dark:bg-charcoal-950/50">
          <p className="text-sm font-medium truncate">{e.attributes?.friendly_name || e.entity_id}</p>
          <p className="text-xs text-charcoal-500 dark:text-charcoal-400">{e.state}</p>
        </div>
      ))}
    </div>
  )
}
