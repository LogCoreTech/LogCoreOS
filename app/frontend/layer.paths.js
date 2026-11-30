// Where the instance owner's private layer lives, for the build tools
// (vite.config.js, tailwind.config.js). Same setting the container uses:
// LOGCORE_LAYER_DIR from the environment, else from docker/.env. Absolute, or
// relative to the docker/ folder (matching docker-compose). Unset = the empty
// docker/layer-empty folder, i.e. a plain install. See docs/MODULE_AUTHORING.md.
import { existsSync, readFileSync } from 'node:fs'
import { dirname, isAbsolute, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const dockerDir = resolve(here, '../../docker')

function fromEnvFile() {
  try {
    const m = readFileSync(resolve(dockerDir, '.env'), 'utf8').match(/^LOGCORE_LAYER_DIR=(.*)$/m)
    return m ? m[1].trim().replace(/^["']|["']$/g, '') : ''
  } catch {
    return ''
  }
}

const raw = (process.env.LOGCORE_LAYER_DIR || '').trim() || fromEnvFile()

export const HAS_LAYER = raw !== ''
export const LAYER_DIR = HAS_LAYER
  ? (isAbsolute(raw) ? raw : resolve(dockerDir, raw))
  : resolve(dockerDir, 'layer-empty')

if (HAS_LAYER && !existsSync(LAYER_DIR)) {
  // Fail loudly: building without the layer would silently drop the owner's
  // modules and brand from their own install.
  throw new Error(`LOGCORE_LAYER_DIR points at ${LAYER_DIR}, which does not exist`)
}
