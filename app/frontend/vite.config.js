import { defineConfig, searchForWorkspaceRoot } from 'vite'
import react from '@vitejs/plugin-react'
import { createHash } from 'node:crypto'
import { cpSync, existsSync, readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
import { LAYER_DIR } from './layer.paths.js'

const here = dirname(fileURLToPath(import.meta.url))
const pkg = JSON.parse(readFileSync(resolve(here, 'package.json'), 'utf8'))

// ── Private layer (optional) ────────────────────────────────────────────────
// Modules: '@layer/modules/<id>/frontend/manifest.js' (picked up by
// src/lib/moduleRegistry.js). Brand: '@layer/brand/brand.json' (+ theme.css,
// public/ icons). Layer files import core code as '@core/...'.
const DEFAULT_BRAND = {
  name: 'LogCore OS',
  shortName: 'LogCore',
  description: 'Your values-driven family life operating system',
  accentHex: '#f97316',
}
const brandFile = join(LAYER_DIR, 'brand', 'brand.json')
const BRAND = { ...DEFAULT_BRAND, ...(existsSync(brandFile) ? JSON.parse(readFileSync(brandFile, 'utf8')) : {}) }
const brandPublic = join(LAYER_DIR, 'brand', 'public')

function dirsWith(root, file) {
  if (!existsSync(root)) return []
  return readdirSync(root).filter(d => !d.startsWith('_') && existsSync(join(root, d, file)))
}

function filesHash(dir) {
  const h = createHash('sha256')
  if (existsSync(dir)) {
    for (const f of readdirSync(dir).sort()) {
      const p = join(dir, f)
      if (statSync(p).isFile()) h.update(f).update(readFileSync(p))
    }
  }
  h.update(JSON.stringify(BRAND))
  return h.digest('hex').slice(0, 10)
}

function layerPlugin() {
  let outDir = resolve(here, 'dist')
  return {
    name: 'logcore-layer',
    configResolved(config) {
      outDir = resolve(config.root, config.build.outDir)
    },
    buildStart() {
      const core = new Set(dirsWith(resolve(here, 'src/module_packages'), 'manifest.js'))
      const clash = dirsWith(join(LAYER_DIR, 'modules'), 'frontend/manifest.js').filter(id => core.has(id))
      if (clash.length) this.error(`Layer module id(s) clash with core modules: ${clash.join(', ')} — rename them`)
    },
    transformIndexHtml(html) {
      return html
        .replace('<title>LogCore OS</title>', `<title>${BRAND.name}</title>`)
        .replace('name="apple-mobile-web-app-title" content="LogCore"', `name="apple-mobile-web-app-title" content="${BRAND.shortName}"`)
        .replace('content="LogCore OS — Your values-driven family life operating system"', `content="${BRAND.name} — ${BRAND.description}"`)
        .replace('name="theme-color" content="#f97316"', `name="theme-color" content="${BRAND.accentHex}"`)
    },
    closeBundle() {
      if (!existsSync(outDir)) return
      if (existsSync(brandPublic)) cpSync(brandPublic, outDir, { recursive: true })
      const manifestPath = join(outDir, 'manifest.json')
      if (existsSync(manifestPath)) {
        const m = JSON.parse(readFileSync(manifestPath, 'utf8'))
        writeFileSync(manifestPath, JSON.stringify({ ...m, name: BRAND.name, short_name: BRAND.shortName, description: BRAND.description, theme_color: BRAND.accentHex }, null, 2))
      }
      // New brand files => new service-worker cache name, so installed phones
      // drop the old cached icons/manifest instead of keeping them forever.
      const swPath = join(outDir, 'sw.js')
      if (existsSync(swPath) && (existsSync(brandFile) || existsSync(brandPublic))) {
        const sw = readFileSync(swPath, 'utf8')
          .replace("const CACHE = 'logcore-v4'", `const CACHE = 'logcore-v4-${filesHash(brandPublic)}'`)
          .replace("title: 'LogCore', body", `title: ${JSON.stringify(BRAND.shortName)}, body`)
        writeFileSync(swPath, sw)
      }
    },
  }
}

export default defineConfig({
  plugins: [react(), layerPlugin()],
  resolve: {
    alias: {
      '@layer': LAYER_DIR,
      '@core': resolve(here, 'src'),
    },
    // Layer files live outside this folder; make their bare imports ('react'…)
    // resolve to this app's copies, never a second one.
    dedupe: Object.keys(pkg.dependencies || {}),
  },
  server: {
    proxy: {
      '/api': 'http://localhost:8000',
    },
    fs: {
      allow: [searchForWorkspaceRoot(process.cwd()), LAYER_DIR],
    },
  },
  build: {
    outDir: 'dist',
    // 'static' not the default 'assets' — the app has an /assets page route,
    // and the backend mount at /assets would shadow it (see main.py).
    assetsDir: 'static',
    sourcemap: false,
  },
})
