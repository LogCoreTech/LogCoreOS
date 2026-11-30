// Tiny labeled-field wrapper used by ContactModal.jsx.
export default function Field({ label, children }) {
  return (
    <label className="block text-sm font-medium mb-1">{label}
      {children}
    </label>
  )
}
