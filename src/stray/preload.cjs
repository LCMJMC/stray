// Loaded into every Node process of a run through NODE_OPTIONS. It notes which
// source line created each top-level entry of the redirected temp folder and
// which line started each child process. Every failure here is swallowed.
// Old syntax on purpose: a syntax error would stop the user's program.
'use strict'
try { if (process.env.STRAY_DIR) install(process.env.STRAY_DIR) } catch (e) { /* no tracing */ }

function install (dir) {
  const fs = require('fs')
  const path = require('path')
  const { fileURLToPath } = require('url')
  const { syncBuiltinESMExports } = require('module')
  const { isMainThread } = require('worker_threads')
  const temp = path.join(dir, 't') + path.sep
  const log = path.join(dir, 'log', 'n' + process.pid + '.jsonl')
  const append = fs.appendFileSync
  const lstat = fs.lstatSync
  const nextTick = process.nextTick
  const now = Date.now
  const { O_CREAT } = fs.constants
  let opening = null // stack of the createWriteStream call whose file is being opened right now

  const write = (event) => { try { append(log, JSON.stringify(event) + '\n') } catch (e) {} }

  // Name of the top-level temp entry a path belongs to, or null.
  // With direct, only when the path is that entry itself.
  const topOf = (p, direct) => {
    try {
      if (p instanceof URL) p = fileURLToPath(p)
      else if (Buffer.isBuffer(p)) p = p.toString()
      if (typeof p !== 'string') return null
      p = path.resolve(p).replace(/^\\\\\?\\/, '')
      if (p.slice(0, temp.length).toLowerCase() !== temp.toLowerCase()) return null
      const names = p.slice(temp.length).split(path.sep)
      return direct && names.length > 1 ? null : names[0] || null
    } catch (e) { return null }
  }

  // The file id survives a rename and changes on delete and recreate.
  const idOf = (name) => {
    try { return String(lstat(temp + name, { bigint: true }).ino) } catch (e) { return null }
  }

  const stackWith = (prepare) => {
    const before = Object.getOwnPropertyDescriptor(Error, 'prepareStackTrace')
    try {
      Error.prepareStackTrace = prepare
      return new Error().stack
    } finally {
      if (before) Object.defineProperty(Error, 'prepareStackTrace', before)
      else delete Error.prepareStackTrace
    }
  }

  // The calling code as V8 knows it, before any source map, with the hash of the script
  // that ran. The report uses it to prove that the line on disk is the code that ran.
  const callSite = () => {
    try {
      const site = stackWith((e, sites) => sites).find((s) => {
        const file = s.getFileName()
        return s.isEval() || (file && file !== __filename && !/^(node:|internal\/)/.test(file))
      })
      if (!site || site.isEval() || site.isAsync()) return null // an async frame only waits
      const file = site.getFileName()
      return {
        file, line: site.getLineNumber(), col: site.getColumnNumber(), hash: site.getScriptHash(),
        node: /\.[cm]?ts$/i.test(file) ? process.execPath : undefined
      }
    } catch (e) { return null }
  }

  // { stack, at }: the stack as the user would see it, and callSite().
  const stackHere = () => {
    const limit = Error.stackTraceLimit
    try {
      Error.stackTraceLimit = 60
      let stack = new Error().stack
      if (typeof stack !== 'string') {
        stack = stackWith(undefined)
      }
      return { stack, at: callSite() }
    } catch (e) { return { stack: '', at: null } } finally { try { Error.stackTraceLimit = limit } catch (e) {} }
  }

  // Hide this file from errors the user sees. The comment after each throw of one makes Node
  // leave out the source excerpt above an uncaught error, which would show that throw.
  const tidy = (err) => {
    try {
      if (typeof err.stack === 'string' && err.stack.includes(__filename)) {
        err.stack = err.stack.split('\n').filter((l) => !l.includes(__filename)).join('\n')
      }
    } catch (e) {}
    return err
  }

  const pathOfResult = (r) => r && typeof r === 'object' && !Buffer.isBuffer(r) ? r.path : r

  // Decide before the call whether it can create an entry. Returns a function to
  // call with the result once it has succeeded, or null when there is nothing to do.
  const watch = (api, at, args) => {
    try {
      if (at === -1) { // mkdtemp: the name is only known afterwards
        const stack = stackHere()
        return (r) => {
          const name = topOf(pathOfResult(r), true)
          if (name) note(api, name, stack)
        }
      }
      const moved = api === 'rename' || api === 'renameSync'
      const recursive = api.startsWith('mkdir') && args[1] && args[1].recursive
      // Only these two also make missing parent folders.
      const name = topOf(args[at], !recursive && !api.startsWith('cp'))
      if (!name) return null
      if (api === 'open' || api === 'openSync') {
        const flags = args[1]
        if (!(typeof flags === 'number' ? flags & O_CREAT : /[wa]/.test(typeof flags === 'string' ? flags : ''))) return null
      }
      if (!moved && idOf(name) !== null) return null
      const stack = opening || stackHere()
      if (opening) api = 'createWriteStream'
      // A recursive mkdir returns the first folder it made.
      return (r) => { if (!recursive || topOf(r, true)) note(api, name, stack, moved) }
    } catch (e) { return null }
  }
  const note = (api, name, stack, moved) => {
    const ino = idOf(name)
    if (ino !== null) write({ k: 'new', t: now() / 1000, name, ino, api, moved: !!moved, ...stack })
  }
  const settle = (done, result) => { try { done(result) } catch (e) {} }

  const patch = (owner, api, make) => {
    const original = owner[api]
    if (typeof original !== 'function') return
    const wrapped = make(original)
    // name, length and util.promisify symbols
    const own = Object.getOwnPropertyDescriptors(original)
    delete own.prototype
    Object.defineProperties(wrapped, own)
    owner[api] = wrapped
  }

  const calls = {
    mkdtemp: -1, mkdtempDisposable: -1, mkdir: 0, writeFile: 0, appendFile: 0, open: 0,
    copyFile: 1, cp: 1, symlink: 1, link: 1, rename: 1
  }
  for (const api of Object.keys(calls)) {
    const at = calls[api]
    patch(fs, api + 'Sync', (original) => function (...args) {
      const done = watch(api + 'Sync', at, args)
      let result
      try { result = original.apply(this, args) } catch (err) { throw tidy(err) /* node-do-not-add-exception-line */ }
      if (done) settle(done, result)
      return result
    })
    patch(fs, api, (original) => function (...args) {
      const last = args.length - 1
      const callback = args[last]
      const done = typeof callback === 'function' ? watch(api, at, args) : null
      if (done) {
        // Handing over through nextTick keeps this file out of stacks seen in the callback.
        args[last] = function (err, ...rest) {
          if (!err) settle(done, rest[0])
          nextTick(callback, err, ...rest)
        }
      }
      try { return original.apply(this, args) } catch (err) { throw tidy(err) /* node-do-not-add-exception-line */ }
    })
    patch(fs.promises, api, (original) => function (...args) {
      const done = watch(api, at, args)
      const promise = original.apply(this, args)
      return done ? promise.then((result) => { settle(done, result); return result }) : promise
    })
  }
  patch(fs, 'createWriteStream', (original) => function (...args) {
    let stream
    try { stream = original.apply(this, args) } catch (err) { throw tidy(err) /* node-do-not-add-exception-line */ }
    // The stream opens its file later, from _construct, where this line is no longer on the stack.
    try {
      const construct = stream._construct
      if (topOf(args[0]) && typeof construct === 'function') {
        const stack = stackHere()
        Object.defineProperty(stream, '_construct', {
          configurable: true,
          writable: true,
          value: function (...args) {
            delete this._construct
            opening = stack
            try { return construct.apply(this, args) } finally { opening = null }
          }
        })
      }
    } catch (e) {}
    return stream
  })

  patch(require('child_process').ChildProcess.prototype, 'spawn', (original) => function (...args) {
    let result
    try { result = original.apply(this, args) } catch (err) { throw tidy(err) /* node-do-not-add-exception-line */ }
    if (this.pid) write({ k: 'spawn', t: now() / 1000, pid: this.pid, ppid: process.pid, ...stackHere() })
    return result
  })
  syncBuiltinESMExports()
  if (isMainThread) write({ k: 'proc', pid: process.pid, ppid: process.ppid })
}
