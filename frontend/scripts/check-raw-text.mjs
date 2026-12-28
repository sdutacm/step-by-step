// Fails the build if user-facing Chinese text is hardcoded outside the zh-CN message catalog.
// Usage: node scripts/check-raw-text.mjs   (run by `pnpm build`)
import { readdirSync, readFileSync, statSync } from 'node:fs'
import { join, relative } from 'node:path'

const ROOT = new URL('../src/', import.meta.url).pathname
const EXEMPT = '/i18n/'
const HAN = /\p{Script=Han}/u
const COMMENT = /^\s*(\/\/|\/\*|\*|<!--)/

function walk(dir) {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name)
    return statSync(path).isDirectory() ? walk(path) : [path]
  })
}

const offenders = []
for (const file of walk(ROOT)) {
  if (!/\.(vue|ts)$/.test(file) || file.includes(EXEMPT)) continue
  readFileSync(file, 'utf8')
    .split('\n')
    .forEach((line, i) => {
      if (HAN.test(line) && !COMMENT.test(line)) {
        offenders.push(`${relative(ROOT, file)}:${i + 1}: ${line.trim()}`)
      }
    })
}

if (offenders.length) {
  console.error(`[check-raw-text] ${offenders.length} hardcoded Chinese string(s) found — use t() instead:\n`)
  for (const o of offenders) console.error('  ' + o)
  process.exit(1)
}
console.log('[check-raw-text] ok')
