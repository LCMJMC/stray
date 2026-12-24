// Renames inside temp keep the creator; renames and copies from outside name their own line.
import { mkdtempSync, mkdirSync, writeFileSync, renameSync, copyFileSync } from 'node:fs'
import { rename } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

const at = (name) => join(tmpdir(), name)
const outside = join(import.meta.dirname, `out-${process.pid}`)
mkdirSync(outside)
writeFileSync(join(outside, 'staged'), 'x')
writeFileSync(join(outside, 'staged2'), 'x')
mkdirSync(join(outside, 'staged-dir'))

const made = mkdtempSync(at('sfx-ren-src-')) // LEAK:ren-inside
renameSync(made, at('sfx-ren-dest'))
renameSync(join(outside, 'staged'), at('sfx-ren-outside.txt')) // LEAK:ren-outside
renameSync(join(outside, 'staged-dir'), at('sfx-ren-outdir')) // LEAK:ren-outdir
await rename(join(outside, 'staged2'), at('sfx-ren-promise.txt')) // LEAK:ren-promise
copyFileSync(import.meta.filename, at('sfx-ren-copied.txt')) // LEAK:ren-copied
