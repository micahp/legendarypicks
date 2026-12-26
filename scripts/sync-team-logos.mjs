// Copies the bundled team logos from the mobile app (mobile/assets/team-logos, one source
// of truth) into public/team-logos so the website serves the same files. Writes a slim
// index.json (aliases and low-contrast marks, without the ESPN url map) for lib/teamLogos.ts.
// Runs before `next dev` and `next build`; public/team-logos is not committed.
import { cpSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const source = join(root, 'mobile/assets/team-logos')
const target = join(root, 'public/team-logos')

const { aliases, lowContrast } = JSON.parse(readFileSync(join(source, 'index.json'), 'utf8'))
rmSync(target, { recursive: true, force: true })
mkdirSync(target, { recursive: true })
let files = 0
for (const group of readdirSync(source)) {
  const dir = join(source, group)
  if (!statSync(dir).isDirectory()) continue
  for (const name of readdirSync(dir)) {
    if (!name.endsWith('.webp')) continue
    mkdirSync(join(target, group), { recursive: true })
    cpSync(join(dir, name), join(target, group, name))
    files++
  }
}
writeFileSync(join(target, 'index.json'), JSON.stringify({ aliases, lowContrast }))
console.log(`team logos: ${files} files -> public/team-logos`)
