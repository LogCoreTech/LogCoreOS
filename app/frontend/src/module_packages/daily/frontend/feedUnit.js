// Feed and pump amounts: the family picks oz or ml once (stored on the server, both phones follow it).
// An amount typed in ml is stored exactly as ml; anything else converts only for display.
export const ML_PER_OZ = 29.5735

// A stored entry's amount as the number to show in `unit` (exact typed ml when it was entered in ml).
export function shownAmount(e, unit, key = 'oz') {
  const oz = e?.[key]
  if (oz == null || oz === '') return ''
  if (unit === 'ml') {
    const ml = e[key === 'oz' ? 'ml' : 'left_ml']
    return ml != null ? ml : Math.round(oz * ML_PER_OZ)
  }
  return Math.round(oz * 100) / 100
}

// The body fields for an amount typed in `unit`: ml goes as ml (exact), oz as oz.
export const amountBody = (n, unit, key = 'oz') => {
  if (unit === 'ml') return { [key === 'oz' ? 'ml' : 'left_ml']: n }
  return { [key]: n }
}
