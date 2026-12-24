import test, { afterEach, beforeEach } from 'node:test'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

let dir
beforeEach(() => { dir = mkdtempSync(join(tmpdir(), 'sfx-clean-nt-')) })
afterEach(() => rmSync(dir, { recursive: true, force: true }))
test('one', () => {})
test('two', () => {})
