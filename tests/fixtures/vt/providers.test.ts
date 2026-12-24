import { mkdtempSync, writeFileSync } from 'node:fs'
import { mkdtemp, writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { beforeEach, describe, expect, it } from 'vitest'
import { makeScratch, type Scratch } from './helpers'

type Kind =
  | 'alpha'
  | 'beta'

interface Provider {
  kind: Kind
}

describe('providers', () => {
  let dir: string
  beforeEach(() => {
    dir = mkdtempSync(join(tmpdir(), 'sfx-vt-each-')) // LEAK:vt-each
  })

  it('sync', () => {
    const provider: Provider = { kind: 'alpha' }
    const made = mkdtempSync(join(tmpdir(), `sfx-vt-sync-${provider.kind}-`)) // LEAK:vt-sync
    expect(made).toContain('sfx-vt-sync-')
  })

  it('async', async () => {
    const made: string = await mkdtemp(join(tmpdir(), 'sfx-vt-async-')) // LEAK:vt-async
    await writeFile(join(tmpdir(), 'sfx-vt-writep.json'), JSON.stringify({ made })) // LEAK:vt-writep
    writeFileSync(join(tmpdir(), 'sfx-vt-write.txt'), dir) // LEAK:vt-write
  })

  it('helpers', () => {
    const one: Scratch = makeScratch('one') // CALL:vt-helper-one
    const two: Scratch = makeScratch('two') // CALL:vt-helper-two
    expect(one.dir).not.toBe(two.dir)
  })
})
