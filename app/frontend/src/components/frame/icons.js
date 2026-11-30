// Line icons for the frame (lucide-react). Areas and modules map to one icon
// each; a module the map doesn't know (a Mod Store or private-layer module)
// falls back to its own emoji from its manifest.
import {
  BookOpen, CalendarCheck, CircleHelp, FolderOpen, Goal, House, Landmark, LayoutGrid, Lightbulb,
  ListChecks, MessageCircle, NotebookPen, Settings, Sparkles, SunMedium, Trash2, UserRound, Users,
  Wallet, CalendarDays,
} from 'lucide-react'

export const AREA_ICONS = {
  today: SunMedium,
  plan: CalendarCheck,
  notes: NotebookPen,
  chat: MessageCircle,
  family: Users,
  money: Wallet,
}

export const MODULE_ICONS = {
  today: SunMedium,
  tasks: ListChecks,
  calendar: CalendarDays,
  goals: Goal,
  notes: NotebookPen,
  journal: BookOpen,
  chat: MessageCircle,
  family: Users,
  contacts: UserRound,
  finance: Wallet,
  homes: House,
  dashboard: LayoutGrid,
  home_assistant: Lightbulb,
  review: Sparkles,
  brain: FolderOpen,
  trash: Trash2,
  settings: Settings,
  help: CircleHelp,
  bank: Landmark,
}

/** <ModuleIcon id="tasks" emoji="✓" className="w-5 h-5" /> */
export function iconFor(id) {
  return MODULE_ICONS[id] || null
}
