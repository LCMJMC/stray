import { mkdtempSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

export interface Scratch {
  dir: string
}

export function makeScratch(label: string): Scratch {
  return { dir: mkdtempSync(join(tmpdir(), `sfx-vt-helper-${label}-`)) } // LEAK:vt-helper
}
