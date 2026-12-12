// 用假的 agent/parallel 把 pipeline.js 整段跑一遍，不起任何 Agent。由 test_pipeline_workflow.py 调用。
// 用法: node pipeline_dryrun.js <pipeline.js> '<args JSON>'
// 输出 JSON：{ result, error, calls: [{ label, phase, model, effort, agentType, prompt }] }
const fs = require('fs')

const src = fs.readFileSync(process.argv[2], 'utf8').replace(/^export const meta/m, 'const meta')
const args = JSON.parse(process.argv[3] || '{}')
const calls = []

// 按 schema 造一个最小的合法返回
function fake(schema) {
  if (!schema) return '完成'
  switch (schema.type) {
    case 'object': {
      const out = {}
      for (const k of schema.required || []) out[k] = fake(schema.properties[k])
      return out
    }
    case 'array': return []
    case 'number': return 1
    case 'boolean': return false
    default: return schema.enum ? schema.enum[0] : 'x'
  }
}

const OVERRIDES = {
  '扫描待 digest': { count: 5, groups: 2, errors: [], skipped: 0, unsure: [] },
  'ingest 分组': { groups: 3, digests: 7, wrap_only: ['raw/digest/_inbox/z.md'], skipped_processed: 1, errors: [] },
  '主持者：准备': { dir: '.claude\\staging\\overview-proposal\\2026-11-24-测试', brief: '说明' },
  '整理裁决': { maps: [
    { name: '甲', candidate: 'A 甲', mode: 'create' },
    { name: '乙', candidate: 'B', mode: 'create' },
    { name: '丙', candidate: 'C 丙', mode: 'extend' },
  ], frame_written: true, needs_user: [] },
  '拼成员读取包': { members: [300, 40, 30], unresolved: [] },
  '落位': { assertions_placed: 5, conflicts: [], needs_user: [] },
}

async function agent(prompt, opts) {
  opts = opts || {}
  calls.push({ label: opts.label, phase: opts.phase, model: opts.model, effort: opts.effort, agentType: opts.agentType, prompt })
  if ((opts.label || '').startsWith('预检')) return `claude-${opts.model}-test`
  if (OVERRIDES[opts.label]) return OVERRIDES[opts.label]
  if (/^ingest \d/.test(opts.label || '')) return { results: [{ digest: 'raw/digest/_inbox/a.md', ok: true, note: '' }] }
  if ((opts.label || '').startsWith('建图 ')) {
    const names = opts.label.split('：').slice(1).join('：').split('、')
    return { maps: names.map(n => ({ name: n, path: `wiki/overviews/${n}.md`, chains: [] })) }
  }
  return fake(opts.schema)
}
const parallel = async thunks => Promise.all(thunks.map(t => t().catch(() => null)))
const pipeline = async () => { throw new Error('dry run 没有实现 pipeline()') }
const phase = () => {}
const log = () => {}

const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor
const body = new AsyncFunction('args', 'agent', 'parallel', 'pipeline', 'phase', 'log', src)
body(args, agent, parallel, pipeline, phase, log)
  .then(result => console.log(JSON.stringify({ result, calls })))
  .catch(error => console.log(JSON.stringify({ error: String(error && error.message || error), calls })))
