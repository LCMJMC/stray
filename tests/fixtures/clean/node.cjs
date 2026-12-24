// Creates and removes temp entries in many ways. Arg 1 picks the way.
const fs = require('fs')
const os = require('os')
const path = require('path')
const { spawnSync } = require('child_process')

const at = (name) => path.join(os.tmpdir(), name)
const must = (e) => { if (e) throw e }
const rm = (p) => fs.rmSync(p, { recursive: true, force: true })

const ways = {
  rmsync() {
    const d = fs.mkdtempSync(at('sfx-clean-rm-'))
    fs.writeFileSync(path.join(d, 'x'), 'x')
    rm(d)
  },
  unlink() {
    fs.writeFileSync(at('sfx-clean-unlink'), 'x')
    fs.appendFileSync(at('sfx-clean-unlink'), 'y')
    fs.unlinkSync(at('sfx-clean-unlink'))
    fs.closeSync(fs.openSync(at('sfx-clean-open'), 'w'))
    fs.unlinkSync(at('sfx-clean-open'))
  },
  async promises() {
    const d = await fs.promises.mkdtemp(at('sfx-clean-pr-'))
    await fs.promises.cp(__dirname, path.join(d, 'c'), { recursive: true })
    await fs.promises.rm(d, { recursive: true })
  },
  callback() {
    fs.mkdtemp(at('sfx-clean-cb-'), (e, d) => { must(e); fs.rmdir(d, must) })
  },
  disposable() {
    fs.mkdtempDisposableSync(at('sfx-clean-disp-')).remove()
  },
  rename() {
    const d = fs.mkdtempSync(at('sfx-clean-ren-'))
    fs.renameSync(d, at('sfx-clean-ren2'))
    fs.rmdirSync(at('sfx-clean-ren2'))
  },
  moveout() {
    fs.writeFileSync(at('sfx-clean-move'), 'x')
    fs.renameSync(at('sfx-clean-move'), path.join(__dirname, `moved-${process.pid}`))
  },
  atexit() {
    const d = fs.mkdtempSync(at('sfx-clean-exit-'))
    process.on('exit', () => rm(d))
  },
  junction() {
    fs.symlinkSync(__dirname, at('sfx-clean-junction'), 'junction')
    fs.rmSync(at('sfx-clean-junction'), { recursive: true })
    if (!fs.existsSync(__filename)) process.exit(1)
  },
  stream() {
    const out = fs.createWriteStream(at('sfx-clean-stream'))
    out.end('x', () => out.on('close', () => fs.unlinkSync(at('sfx-clean-stream'))))
  },
  child() {
    spawnSync(process.execPath, [__filename, 'rmsync'], { stdio: 'inherit' })
  },
}
ways[process.argv[2]]()
