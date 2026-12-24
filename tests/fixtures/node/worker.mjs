import { Worker } from 'node:worker_threads'

const worker = new Worker(new URL('./worker-body.mjs', import.meta.url))
await new Promise((resolve, reject) => worker.on('exit', resolve).on('error', reject))
