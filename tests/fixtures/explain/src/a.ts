import { mkdtempSync } from 'node:fs'
import { mkdtemp } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import path, { join } from 'node:path'

export const one = () => mkdtempSync(join(tmpdir(), 'sfx-ex-single-')) // LEAK:ex-single
export const two = () => mkdtempSync(path.join(tmpdir(), "sfx-ex-double-")) // LEAK:ex-double
export const three = () => mkdtempSync(`${tmpdir()}/sfx-ex-template-`) // LEAK:ex-template
export async function four() {
  return await mkdtemp(join(tmpdir(), 'sfx-ex-promise-')) // LEAK:ex-promise
}
