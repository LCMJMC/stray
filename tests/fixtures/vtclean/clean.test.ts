import { existsSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { afterEach, beforeEach, expect, it } from 'vitest'

let dir: string
beforeEach(() => {
  dir = mkdtempSync(join(tmpdir(), 'sfx-clean-vt-'))
})
afterEach(() => rmSync(dir, { recursive: true, force: true }))

it('writes', () => {
  writeFileSync(join(dir, 'x'), 'x')
  expect(existsSync(join(dir, 'x'))).toBe(true)
})
it('writes again', () => {
  writeFileSync(join(dir, 'y'), 'y')
})
