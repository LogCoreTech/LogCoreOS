// App name and brand color. A private layer can set its own in
// '@layer/brand/brand.json' (read at build time; the backend reads the same
// file for the PWA manifest, services/layer_service.brand()). The eager glob
// is "import it if it exists": no layer file means an empty match.
const found = import.meta.glob('@layer/brand/brand.json', { eager: true, import: 'default' })
const layerBrand = Object.values(found)[0] || {}

export const BRAND = {
  name: 'LogCore OS',
  shortName: 'LogCore',
  description: 'Your values-driven family life operating system',
  accentHex: '#f97316',
  ...layerBrand,
}
