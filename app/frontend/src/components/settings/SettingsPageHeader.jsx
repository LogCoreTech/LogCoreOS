import { useNavigate } from 'react-router-dom'
import { ArrowLeft } from 'lucide-react'

// A settings page's header: back arrow + title on the left, up to two
// optional buttons (children) on the right, as every page header does.
export default function SettingsPageHeader({ title, backTo, backLabel = 'Back', children }) {
  const navigate = useNavigate()
  return (
    <div className="flex items-center justify-between gap-3 flex-wrap">
      <span className="flex items-center gap-2 min-w-0">
        <button
          type="button"
          onClick={() => (backTo ? navigate(backTo) : navigate(-1))}
          className="btn-icon -ml-2 shrink-0"
          aria-label={backLabel === 'Back' ? 'Back' : `Back to ${backLabel}`}
          title={backLabel}
        >
          <ArrowLeft className="w-5 h-5" strokeWidth={1.75} />
        </button>
        <h1 className="page-title truncate">{title}</h1>
      </span>
      {children && <div className="flex items-center gap-2 shrink-0">{children}</div>}
    </div>
  )
}
