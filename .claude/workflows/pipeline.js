export const meta = {
  name: 'pipeline',
  description: '知识库管线：素材到 Overview 提案；确认后建图；确认后落位、回填关系',
  whenToUse: '由 /pipeline 调用，用 scriptPath 指向项目里的这个文件。args.stage 取 propose、build 或 place，每段跑到下一个人工裁决点就停',
  phases: [
    { title: '预检', detail: '本段要用的每个模型各空调用一次，配错了当场停' },
    { title: '扫描', detail: '脚本找出待 digest 的素材，一份一张任务单', model: 'sonnet' },
    { title: 'Digest', detail: '一份素材一个 Agent，并发池里同时最多 6 个', model: 'opus' },
    { title: '准备', detail: '脚本重查状态、一份整理稿一张任务单、拼读取包', model: 'sonnet' },
    { title: 'Ingest', detail: '一份整理稿一个 Agent，并发池里同时最多 6 个；跨份查重、log、index 由收尾 Agent 统一做', model: 'opus' },
    { title: '提案', detail: '单 Agent 双方法，或 args.team 时演绎轨、归纳轨加主持者', model: 'opus' },
    { title: '建图', detail: '一张图一个 Agent，并发池里同时最多 6 个', model: 'opus' },
    { title: '核对', detail: '脚本核对成员覆盖、无主论断、多归属、frame.md 状态', model: 'sonnet' },
    { title: '落位', detail: '给论断写归属', model: 'sonnet' },
    { title: '回填', detail: '回填关联断言、log、论断属性、index、lint', model: 'opus' },
  ],
}

// 每一步默认用什么模型和 effort。digest、ingest、提案、建图四项必须和对应 SKILL.md 的 frontmatter 一致，
// 由 .claude/tests/test_pipeline_models.py 校验；其余几项只在这个工作流里用。某一次要换档时传 args.models，见下面。
const MODELS = {
  scan: { model: 'sonnet', effort: 'low' },
  digest: { model: 'opus', effort: 'medium' },
  ingest: { model: 'opus', effort: 'high' },
  proposal: { model: 'opus', effort: 'high' },
  build: { model: 'opus', effort: 'high' },
  place: { model: 'sonnet', effort: 'medium' },
  backfill: { model: 'opus', effort: 'medium' },
}

// 每个 phase 里的 Agent 用 MODELS 的哪一项。run() 按它校验，
// .claude/scripts/workflow_runs.py models 也按它把运行记录里的实际模型和 MODELS 对比。any 表示不限。
const PHASE_KEY = {
  '预检': 'any',
  '扫描': 'scan',
  'Digest': 'digest',
  '准备': 'scan',
  'Ingest': 'ingest',
  '提案': 'proposal',
  '建图': 'build',
  '核对': 'scan',
  '落位': 'place',
  '回填': 'backfill',
}

const a = args || {}
const stage = a.stage || 'propose'

// args.models 按步骤换档，只对这一次运行生效：{"digest": {"model": "sonnet"}, "ingest": {"effort": "medium"}}。
// 没写的步骤和字段用 MODELS 的默认值。事后核对时把同一个对象传给 workflow_runs.py models --models。
for (const k of Object.keys(a.models || {})) {
  if (!MODELS[k]) throw new Error(`args.models 里的「${k}」不是 MODELS 的步骤，可选：${Object.keys(MODELS).join('、')}`)
  const v = a.models[k] || {}
  for (const f of Object.keys(v)) {
    if (f !== 'model' && f !== 'effort') throw new Error(`args.models.${k} 只能写 model 和 effort，多了「${f}」`)
  }
  MODELS[k] = { ...MODELS[k], ...v }
}

// digest、ingest、建图同时跑的 Agent 数上限，args.pool 可以改。撞上用量上限时，在跑的 Agent 一起中断，
// 续跑时这些 Agent 从头再来；同时开得越多，白花的越多。
const POOL = a.pool || 6

// 并发池：最多 limit 个同时跑，做完一个补一个。返回值同 parallel()：按原顺序，失败的是 null
async function pooled(thunks, limit = POOL) {
  const out = thunks.map(() => null)
  let next = 0
  const worker = async () => {
    while (next < thunks.length) {
      const k = next++
      try { out[k] = await thunks[k]() } catch (e) { out[k] = null }
    }
  }
  await parallel(Array.from({ length: Math.min(limit, thunks.length) }, () => worker))
  return out
}

const HALT = '流程里遇到 Skill 规定的暂停点（要用户裁决、确认或回答的事）时，不替用户决定，' +
  '停在那里，把要问的事写进返回值的 needs_user。'

// 看得到用户原话、一次只有一个在跑的 Agent（整理裁决、落位、回填）才能代裁：并行的 Agent 不写 wiki/rulings.md
const DELEGATE = '例外：用户原话明说把内容类裁决交给你代做的（如“按你的建议来”“这批你代做”），按 CLAUDE.md「人工裁决」照你的建议定，' +
  '按 .claude/contract.md「代裁记录 rulings.md」记进 wiki/rulings.md，挂上的图在 frontmatter 写 pending_rulings，不停；' +
  '难以回头的事不在此列，照旧列进 needs_user。'

// 各 Agent 共用的命令写法，针对最容易写错的几类工具调用
const COMMON = '\n\n命令约定：Python 一律加 `-X utf8`，命令名照本机，`python` 或 `python3`。路径写仓库相对路径；非写绝对路径不可时用正斜杠，Windows 上写成 `D:/` 这样盘符加正斜杠，不写 /c/ 或 /d/ 开头的路径。' +
  '文件名先用 Glob 或 ls 查到再用，不凭记忆拼。中文内容写进文件一律用 Write 或 Edit 工具，不用 heredoc、printf、echo、PowerShell 数组拼字符串。' +
  'grep 计数可能为 0 时命令末尾加 `|| true`。脚本的 JSON 输出按它文档字符串里写明的字段读，不猜结构。' +
  '单个文件超过约 2 万 token 时用 offset/limit 分段读。你是工作流里的子 Agent：不调用 update_plan、wrap_up 这类会话界面工具，不提交 git。'

const STAGING = '.claude/staging/pipeline/'
const PROPOSAL_DIR = '.claude/staging/overview-proposal/'

// 目录统一成正斜杠、以 / 结尾。工作流解析器不认含反斜杠的正则字面量，所以用 split/join。
function slashDir(p) {
  const s = String(p || '').trim().split(String.fromCharCode(92)).join('/')
  return s.endsWith('/') ? s : s + '/'
}

const pad = (n, w) => String(n).padStart(w, '0')
// 任务单编号的位数：至少两位，份数上百时跟着加。和 pipeline_prep.py 的 task_name 同一规则
const taskPad = (k, total) => pad(k, Math.max(2, String(total).length))
const BT = '`' // 模板字符串里要写反引号时用它，不写反斜杠转义
// 要经命令行传给脚本的 JSON：非 ASCII 字符写成 Unicode 转义，哪种 shell、哪种编码都不会把中文传坏
const BS = String.fromCharCode(92)
const asciiJson = v => JSON.stringify(v).split('').map(c => c.charCodeAt(0) < 128 ? c : BS + 'u' + c.charCodeAt(0).toString(16).padStart(4, '0')).join('')
const STR_LIST = { type: 'array', items: { type: 'string' } }

function run(key, prompt, opts) {
  const want = PHASE_KEY[opts.phase]
  if (want !== key && want !== 'any') throw new Error(`phase「${opts.phase}」应当用 MODELS.${want}，这里用了 ${key}`)
  return agent(prompt + COMMON, { ...MODELS[key], ...opts })
}

// 本段要用的每个模型各空调用一次。模型别名配错了，不预检要到用到那一段才报错。
async function preflight(keys) {
  phase('预检')
  const models = [...new Set(keys.map(k => MODELS[k].model))]
  const rs = await parallel(models.map(m => () => agent('这是模型预检，只回复你的模型 ID，不调用任何工具。',
    { model: m, effort: 'low', label: `预检 ${m}`, phase: '预检' })))
  const dead = models.filter((m, i) => !rs[i])
  if (dead.length) throw new Error(`模型预检失败：${dead.join('、')} 没有返回。检查模型别名和环境变量后再跑`)
  log('预检：' + models.map((m, i) => `${m} → ${String(rs[i]).trim().slice(0, 60)}`).join('；'))
  return models.map((m, i) => ({ alias: m, reply: String(rs[i]).trim().slice(0, 60) }))
}

// ───────── 第一段：素材 → digest → 论断 → Overview 提案 ─────────
async function propose() {
  const checked = await preflight(['scan', 'digest', 'ingest', 'proposal'])

  phase('扫描')
  const quoted = (a.sources || []).map(s => `"${s}"`).join(' ')
  const scan = await run('scan',
    '运行 `python -X utf8 .claude/scripts/pipeline_prep.py scan' + (a.sources ? ` --sources ${quoted}` : '') + '`，' +
    '它只读 raw 和 wiki，只写 .claude/staging/pipeline/。不改任何别的文件。' +
    '原样返回它输出的 JSON 里的：to_digest 的条数（count）、groups、errors、text_problems、skipped、unsure。',
    { label: '扫描待 digest', phase: '扫描', schema: { type: 'object',
      properties: { count: { type: 'number' }, groups: { type: 'number' }, errors: STR_LIST, text_problems: STR_LIST,
        skipped: { type: 'number' }, unsure: { type: 'array', items: { type: 'object',
          properties: { source: { type: 'string' }, like: { type: 'string' } }, required: ['source', 'like'] } } },
      required: ['count', 'groups', 'errors', 'skipped', 'unsure'] } })
  log(`待 digest ${scan.count} 份，${scan.groups} 张任务单；重复或写明不做的跳过 ${scan.skipped} 份`)
  if (scan.unsure.length) log(`可能和已有素材重复、没有派的 ${scan.unsure.length} 份：${scan.unsure.map(u => `${u.source}（像 ${u.like}）`).join('；')}`)
  if ((scan.text_problems || []).length) log(`没转成 md 文本 ${scan.text_problems.length} 份，这几份由 Agent 自己读原件：${scan.text_problems.join('；')}`)

  // 一份素材一张任务单、一个 Agent，在并发池里跑，做完一个补一个
  phase('Digest')
  const SUM = { type: 'object', properties: {
    results: { type: 'array', items: { type: 'object', properties: { source: { type: 'string' },
      digest: { type: 'string' }, ok: { type: 'boolean' }, note: { type: 'string' } }, required: ['source', 'ok', 'note'] } },
    needs_user: STR_LIST }, required: ['results'] }
  const sumTasks = Array.from({ length: scan.groups }, (_, k) => `${STAGING}digest/group-${taskPad(k + 1, scan.groups)}.json`)
  const digestd = (await pooled(sumTasks.map((task, k) => () =>
    run('digest',
      `按 .claude/skills/digest/SKILL.md 处理一份素材。任务单：${task}（JSON）。\n` +
      `第一步，在同一条消息里并行做两件：用 Read 读任务单；跑 ${BT}python -X utf8 .claude/scripts/digest_meta.py check --task "${task}"${BT}，` +
      '它只查任务单里 target 这一份、打印几行。\n' +
      '任务单的 items 里只有这一份：source 是素材路径，text 是转好的 md 文本，target 是产物路径，from_source 是按原稿推出的系列和发布日期；' +
      '另有 template 模板、check（就是上面那条检查命令）、known_authors 和 known_series 库里已有的作者和系列写法、' +
      'fields_contract 契约「整理稿的字段与位置」一节的原文。\n' +
      '检查的结果分三种情况。\n' +
      '显示“通过”：target 已经存在而且写完了，直接返回 ok=true，note 写“已存在，检查通过”，不读 Skill、模板和原文，不重写。\n' +
      '显示“要补”：target 已经存在但没写完，只补它列出的几项（缺节的先读 Skill 和 template，再读原文补写那一节），再跑到“通过”后返回。\n' +
      '显示“找不到这份整理稿”：还没写。读 Skill 和 template；text 不为 null 时读 text 当原文，不自己找工具转 PDF，为 null 时读 source。' +
      '读完原文、写完整理稿、按 Skill 自查过，再跑一次检查，到“通过”再返回。' +
      '作者、系列、发布日期照任务单填：作者和系列先在 known_authors、known_series 里找，有就照抄那个写法；from_source 里有的照它填；' +
      '怎么认、认不出怎么办看 fields_contract。不翻库里别的整理稿查取值，不另读 .claude/contract.md。' +
      '产物写到 target，路径和文件名都不改。不要找别的整理稿当格式样例，template 就是格式依据。' +
      '并行说明：别的 Agent 正同时处理其他素材，你只写这一份的 target。' + HALT +
      '返回 results 一项：source、整理稿的仓库相对路径 digest、ok、note。没写成就 ok=false 并说明原因。',
      { label: `digest ${k + 1}/${scan.groups}`, phase: 'Digest', schema: SUM })
  ))).map((r, k) => r || { failed: true, note: 'Agent 没有返回', task: sumTasks[k] })

  // 派发前由脚本重查状态：processed 的不派，只缺日志的直接交给收尾，其余一份一张任务单
  phase('准备')
  const prep = await run('scan',
    '运行 `python -X utf8 .claude/scripts/pipeline_prep.py groups`。它重查 raw/digest/ 下每份整理稿的摄入状态，' +
    '只写 .claude/staging/pipeline/ingest/。不改任何别的文件。原样返回它输出的 JSON 里的 groups、digests、' +
    'wrap_only、skipped_processed、errors。',
    { label: 'ingest 分组', phase: '准备', schema: { type: 'object', properties: {
      groups: { type: 'number' }, digests: { type: 'number' }, wrap_only: STR_LIST,
      skipped_processed: { type: 'number' }, errors: STR_LIST }, required: ['groups', 'digests', 'wrap_only', 'errors'] } })
  log(`ingest：${prep.digests} 份，${prep.groups} 张任务单；已完成跳过 ${prep.skipped_processed || 0} 份；只差日志 ${prep.wrap_only.length} 份`)

  // 一份整理稿一个 Agent，在并发池里跑，做完一个补一个。每个只写自己的论断页和自己整理稿末尾的关系图，
  // log、index 这些共享文件和跨份查重留给收尾 Agent 一次做完。
  phase('Ingest')
  const ING = { type: 'object', properties: {
    results: { type: 'array', items: { type: 'object', properties: { digest: { type: 'string' },
      ok: { type: 'boolean' }, assertions: { type: 'number' }, pages: STR_LIST, note: { type: 'string' } },
      required: ['digest', 'ok', 'note'] } },
    needs_user: STR_LIST }, required: ['results'] }
  const groupTasks = Array.from({ length: prep.groups }, (_, k) => `${STAGING}ingest/group-${taskPad(k + 1, prep.groups)}.md`)
  const groupResults = await pooled(groupTasks.map((task, k) => () => run('ingest',
    `按 .claude/skills/ingest/SKILL.md 处理一份整理稿。任务单：${task}，是直接读的 Markdown，用 Read 读一遍，不写脚本解析。\n` +
    '任务单里只有这一份整理稿：路径（digest）、状态（status：new，或 incomplete 及缺项）、原始素材（raw_path）、原文的 md 文本（text）、论断页模板（template），' +
    '「命令」一节是开始前和收尾各跑一次的两条命令，existing_pack 一节是按字面重合度挑出的可能相关的已有论断（前几条是卡面，其余只有「论断」「问题」两节）。' +
    '先读任务单、Skill、模板和 existing_pack 列出的每一片。' +
    '判断“已被已有论断覆盖”时以读取包为起点，拿不准再打开原页，不逐页翻全库。\n' +
    '开始前先跑「命令」里 ingest_status.py 那一条：已经有这份整理稿的论断页时（上次中断留下的，任务单的状态可能还写着 new），' +
    '先读这些页的「问题」「论断」两节，从整理稿里还没拆的部分接着写，已有的页不重写、不换名另建。\n' +
    'raw 对照按 Skill「读源」：整理稿不是本会话生成的，对照原文；任务单给了 text 就读 text，不自己找工具转 PDF。预计超过约 20 条论断时，按 Skill「输入」里的节奏约 20 条一段，写完一段查一遍再写下一段。' +
    '这一份的论断之间有关联时互相打双链；依据里出现已有概念卡的卡名或别名时链到卡，按 Skill「双链」。incomplete 的沿用原文件名补齐。\n' +
    '建页：论断直接写在 wiki/assertions/ 下（库根目录有 论断库/ 的是 论断库/assertions/，下同），文件名按 .claude/contract.md「命名」带来源前缀。写之前先确认 wiki/assertions/ 和它的子文件夹里都没有这个文件名；' +
    '已存在且不是这份整理稿的论断的不覆盖，换名并在 note 里说明。一段里的新页面在同一条消息里并行发 Write 写完，不要一页一轮。' +
    '关系图用 Edit 追加到整理稿末尾，整理稿已有内容不改。\n' +
    '并行说明：别的 Agent 正同时处理其他整理稿，同批别的整理稿的新论断你看不到，跨份的重复由收尾查。你只写这一份的论断页和这份整理稿末尾的关系图；' +
    '不写 wiki/log.md，不跑 build_index.py，不改别的论断页，这些由收尾统一做。Skill「收尾」这里只做一件：' +
    '跑「命令」里 ingest_check.py 那一条，它一次查完摄入状态、关系图和这份产物的 lint，只打印要处理的几行；' +
    '修完它列出的红灯和关系图问题再跑一次，直到没有。这时状态是 incomplete、缺项只剩“日志”属预期。' + HALT +
    '返回 results 一项：digest（整理稿路径）、ok、新建或更新的论断数、论断页路径、note。没做完就 ok=false 并说明原因。',
    { label: `ingest ${k + 1}/${prep.groups}`, phase: 'Ingest', schema: ING })))
  const ingested = groupResults.map((r, k) => r || { task: groupTasks[k], failed: true, note: 'Agent 没有返回' })

  const anyDone = groupResults.some(r => r && (r.results || []).some(x => x.ok)) || prep.wrap_only.length > 0
  const wrap = !anyDone ? null : await run('ingest',
    `本轮 ingest 的各份已经并行完成拆解、建页和整理稿关系图，没有写 log、没有跑 build_index。` +
    `你做 .claude/skills/ingest/SKILL.md「收尾」，范围是 ${STAGING}ingest/plan.json 里的整理稿和 wrap_only。\n` +
    '1. 查重：运行 `python -X utf8 .claude/scripts/pipeline_prep.py dedup`，它按标题和「论断」一节的字面相似度列出候选对 pairs（a 是本轮新页，b 是全库任一页）。' +
    '只裁这些候选对：读两页的「论断」「对手」「依据」三节，按 Skill「拆解」第 4 条判断是不是同一主张。是就合并进先有的那一页（按 Skill「写页面」增量合并），' +
    '删掉本轮新建的重复页，并把指向它的双链（含整理稿关系图的节点索引）改指合并后的页；不是就跳过。没列出的不另找。\n' +
    '2. 按 .claude/contract.md「操作日志 log.md」为每份整理稿追加 Ingest 记录，至少链接一条它的论断；同一批写一条汇总也可以，但每份整理稿都要有被链接的论断。已有记录的不重复写。\n' +
    '3. 运行 `python -X utf8 .claude/scripts/digest_meta.py place --apply`，把整理稿按作者和系列归位（见 .claude/contract.md「整理稿的字段与位置」），' +
    '再运行 `python -X utf8 .claude/scripts/build_index.py`。\n' +
    '4. 运行 `python -X utf8 .claude/scripts/lint.py`，修本轮论断页的红灯，历史问题单独报告，不说成全库通过。\n' +
    '5. 运行 `python -X utf8 .claude/scripts/pipeline_prep.py status`，原样列出 not_processed。' + HALT,
    { label: 'ingest 收尾（查重、log、整理稿归位、index、lint）', phase: 'Ingest', schema: {
      type: 'object', properties: { merged: STR_LIST, not_processed: STR_LIST, lint: { type: 'string' },
        needs_user: STR_LIST }, required: ['not_processed', 'lint'] } })

  const head = { stage: 'propose', preflight: checked, scan, digestd, prep, ingested, wrap }
  if (a.until === 'ingest') return { ...head, next: '按要求停在 ingest 之后，没有提案' }

  phase('提案')
  const scope = a.scope ||
    '全部还没进图的论断（belongs_to 为空，列在 wiki/assertions/index.md）。库里已有 Overview 时，先按「按变化分流」把能放进已有地图的单独归位，其余的提新候选'
  const PROP = { type: 'object', properties: { dir: { type: 'string' }, proposal: { type: 'string' },
    needs_user: STR_LIST }, required: ['dir', 'proposal'] }
  const deliver = `终稿写进该目录的 proposal.md，完整去向清单写进 placement.csv。` +
    '返回目录路径，以及写给用户的聊天正文：按 proposal-team.md「终稿怎么写」给终稿三段，再列出 disputes.md「交给用户裁决」各项的标题和待定的论断（逐条写缺什么，一屏列不下时按缺什么分组给条数）；' +
    '这一轮只有增量直接归位、没有用双方法时，按 Skill「提案」交付要求写（一览、需要裁决的事项、各候选、待定与出界、末尾的阅读范围）。' +
    '不建图、不写 wiki/ 下任何正式页面、不设归属、不移动文件。'

  let proposal
  if (!a.team) {
    proposal = await run('proposal',
      `按 .claude/skills/overview/SKILL.md「提案」做 Overview 边界提案。范围：${scope}。` +
      '按 .claude/skills/overview/references/proposal-team.md「单 Agent 执行」做单 Agent 双方法，不派子代理，不扮演两轨和主持者；库里已有地图时先按「增量双轨」分堆，放得进的直接归位，放不进的达到触发线才用双方法。' +
      (a.purpose ? `用户说的用途：${a.purpose}。` : '用途用户还没说，提案里写明按什么用途判断，列进需要裁决的事项。') +
      `工作文件目录用 ${PROPOSAL_DIR}{今天的日期 YYYY-MM-DD}-{范围名}/。` + deliver,
      { label: '单 Agent 提案', phase: '提案', schema: PROP })
  } else {
    proposal = await teamProposal(scope, PROP, deliver)
  }
  if (proposal && proposal.dir) proposal.dir = slashDir(proposal.dir)
  return { ...head, proposal, next: '把 proposal 交给用户裁决；用户的裁决原话作为 decisions 传给 stage=build' }
}

// 双轨提案：协议见 .claude/skills/overview/references/proposal-team.md。
// 工作流里成员不能互发消息，对质一轮按协议的备用做法派同类型的新成员，读文件后回应。
// 轨道 Agent 只有 Write 没有 Edit：对质回应写成独立文件，不往两千多行的轨道文件末尾追加，也不整份重写。
async function teamProposal(scope, PROP, deliver) {
  const protocol = '协议以 .claude/skills/overview/references/proposal-team.md 为准。'
  const setup = await run('proposal',
    `你是双轨提案的主持者，这一步只做派出前的准备。${protocol}范围：${scope}。` +
    (a.purpose ? `用户说的用途：${a.purpose}。` : '用途未定，写明。') +
    `建工作目录 ${PROPOSAL_DIR}{今天的日期 YYYY-MM-DD}-{范围名}/。按协议「协作方式」第 1 步只看 index、论断标题和来源清单，` +
    '不读整理稿，不形成自己的分法。返回目录路径和发给两轨的说明（范围、用途、授权材料、各自的轨道文件路径）。',
    { label: '主持者：准备', phase: '提案', schema: { type: 'object',
      properties: { dir: { type: 'string' }, brief: { type: 'string' } }, required: ['dir', 'brief'] } })
  const dir = slashDir(setup.dir)
  const files = {
    'overview-deductive-track': { track: `${dir}deductive.md`, reply: `${dir}deductive-对质回应.md` },
    'overview-inductive-track': { track: `${dir}inductive.md`, reply: `${dir}inductive-对质回应.md` },
  }

  const track = (type, extra) => run('proposal', `${setup.brief}\n\n你的轨道文件：${files[type].track}。${extra}`,
    { label: type, phase: '提案', agentType: type })
  await parallel(Object.keys(files).map(type => () =>
    track(type, '按你的轨道定义独立出稿，写完回“完成”和文件路径。')))

  await run('proposal',
    `你是双轨提案的主持者。${protocol}两轨都已交稿：${files['overview-deductive-track'].track}、${files['overview-inductive-track'].track}。` +
    `按「协作方式」第 3 步对照，写 ${dir}disputes.md 的第 1–5 节和 ${dir}compare.csv，只做对照，不裁定。返回“完成”。`,
    { label: '主持者：对照', phase: '提案' })

  await parallel(Object.keys(files).map(type => () => track(type,
    `对质一轮：读 ${dir}disputes.md 和对方轨道文件的相关部分，按协议「协作方式」第 4 步写对质回应。` +
    `你是同类型的新成员，先读你自己那份轨道文件。对质回应用 Write 写进一个新文件 ${files[type].reply}，` +
    '不改你的轨道文件，也不整份重写它。写完回“完成”和文件路径。')))

  return run('proposal',
    `你是双轨提案的主持者。${protocol}两轨的对质回应在 ${files['overview-deductive-track'].reply} 和 ` +
    `${files['overview-inductive-track'].reply}，轨道文件本身没有改。两份都要读；某一份不存在时，在 disputes.md「对质与谈拢」里如实写“该轨没有交对质回应”，不当成该轨无话可说。` +
    '按「协作方式」第 5–6 步和「裁定流程」裁定，写完 disputes.md 第 6–12 节，compare.csv 补上终稿一列，按「终稿怎么写」合成终稿。' +
    '在「对质与谈拢」开头注明：对质由新派的同类型成员完成，主持者分成了几个 Agent 先后进行，靠工作文件衔接。' +
    `目录就是 ${dir}。` + deliver,
    { label: '主持者：裁定与终稿', phase: '提案', schema: PROP })
}

// ───────── 第二段：用户裁决提案之后，建图 ─────────
async function build() {
  if (!a.dir || !a.decisions) throw new Error('stage=build 需要 args.dir（提案目录）和 args.decisions（用户裁决原话）')
  const dir = slashDir(a.dir)
  const checked = await preflight(['build', 'scan'])
  phase('建图')
  const plan = await run('build',
    `提案目录：${dir}（proposal.md、placement.csv，用了双方法时还有 disputes.md）。\n` +
    `用户对提案的裁决，原话如下：\n"""\n${a.decisions}\n"""\n` +
    '按 .claude/skills/overview/SKILL.md「提案」第 6 步：确认下来的内容里有全库层的（总问题、总主轴、跨领域判据），写进这组图的 frame.md（放哪见 .claude/contract.md「文件夹库」）；没有就不写。\n' +
    '然后列出要建或要改的每张地图：确认的正式名称、它在 placement.csv 里的候选名（原样照抄「候选」那一列的写法）、是新建还是往已有 Overview 里加成员。' +
    (a.domains ? `只处理这些地图：${JSON.stringify(a.domains)}。` : '') +
    '用户原话没覆盖到的裁决事项，或原话有歧义的，不替用户定，列进 needs_user，对应地图不列。' + DELEGATE +
    '代裁的每一条，把编号列进它挂上的那张图的 rulings；新编号列进 rulings_added。' +
    '只写框架页和 rulings.md，不写别的页面。',
    { label: '整理裁决', phase: '建图', schema: { type: 'object', properties: {
      maps: { type: 'array', items: { type: 'object', properties: {
        name: { type: 'string' }, candidate: { type: 'string' }, mode: { type: 'string', enum: ['create', 'extend'] },
        rulings: STR_LIST },
        required: ['name', 'candidate', 'mode'] } },
      frame_written: { type: 'boolean' }, rulings_added: STR_LIST, needs_user: STR_LIST },
      required: ['maps', 'needs_user'] } })
  if (!plan.maps.length) return { stage: 'build', dir, preflight: checked, frame_written: plan.frame_written,
    needs_user: plan.needs_user, maps: [], next: '没有可建的图，先把 needs_user 交给用户' }

  // 读取包：每张图的成员论断（卡面、角色、来源整理稿）拼好，建图 Agent 不用逐页翻
  const MAPS_FILE = `${STAGING}build/maps.json`
  const packed = await run('scan',
    `运行 ${BT}python -X utf8 .claude/scripts/pipeline_prep.py pack-members --dir "${dir}" --maps -${BT}，` +
    '把下面单独一行的那段 JSON 从标准输入传给它（Bash 里用带引号定界符的 heredoc）。不用 Write 工具，JSON 一个字符都不改，中文在里面写成了转义，照抄。' +
    `脚本自己把它存成 ${MAPS_FILE}，只写 .claude/staging/pipeline/build/。原样返回它输出的 tasks 里每项的 members（按顺序）和 unresolved。\n` +
    asciiJson(plan.maps) + '\n',
    { label: '拼成员读取包', phase: '准备', schema: { type: 'object', properties: {
      members: { type: 'array', items: { type: 'number' } }, unresolved: STR_LIST }, required: ['members', 'unresolved'] } })
  const maps = plan.maps.map((m, i) => ({ ...m, members: packed.members[i] || 0, task: `${STAGING}build/map-${taskPad(i + 1, plan.maps.length)}.json` }))

  // 一张图一个 Agent，成员多的先派，在并发池里跑
  const bins = [...maps].sort((x, y) => y.members - x.members).map(m => ({ maps: [m] }))
  log(`建图：${maps.length} 张图，一张一个 Agent`)

  const MAP = { type: 'object', properties: { name: { type: 'string' }, path: { type: 'string' },
    chains: { type: 'array', items: { type: 'object', properties: { name: { type: 'string' },
      members: { type: 'number' }, question: { type: 'string' } }, required: ['name', 'members', 'question'] } },
    handoffs: { type: 'array', items: { type: 'object', properties: { assertion: { type: 'string' }, to: { type: 'string' } },
      required: ['assertion', 'to'] } },
    blind_spots: STR_LIST, failed_checks: STR_LIST, needs_user: STR_LIST }, required: ['name', 'path', 'chains'] }
  const MAPS = { type: 'object', properties: { maps: { type: 'array', items: MAP } }, required: ['maps'] }
  const allNames = maps.map(m => m.name)
  const results = await pooled(bins.map((b, i) => () => run('build',
    `按 .claude/skills/overview/SKILL.md「建图」建下面这张 Overview：\n` +
    b.maps.map(m => `- ${m.mode === 'extend' ? '往已有的' : '新建'}「${m.name}」，任务单 ${m.task}` +
      ((m.rulings || []).length ? `；这张图挂着代裁 ${m.rulings.join('、')}，frontmatter 写 pending_rulings: ${JSON.stringify(m.rulings)}（往已有的图里加时，并进它原有的编号）` : '')).join('\n') + '\n' +
    '任务单里有 placement.csv 的候选名、成员数、成员读取包 member_pack（每条成员的卡面、角色、页面路径和来源整理稿 路径）和找不到页面的成员 unresolved。' +
    '列成员、搭逻辑链先读读取包，不用 sed/grep 逐页翻论断；写关系叙事要用到依据、案例和数字时，再打开对应论断页和整理稿段落。' +
    'unresolved 非空时那几条列进 needs_user，不猜。\n' +
    `以 ${dir}proposal.md 和用户裁决为准；目录里有 disputes.md 时，各候选的边界和改判条件在它的「各候选的边界」一节。用户裁决原话：\n"""\n${a.decisions}\n"""\n` +
    '只做建图（第 1–8 步），只写这组图的 overviews/ 下这张图和它同名的成员表 CSV（位置见 .claude/contract.md「目录与归属」），以及提案目录里这张图的查漏记录 leftover-{图名}.md。' +
    '某张图的页面已经存在（多半是上次建图被中断时留下的）：先按 Skill「完成标准」核它，完整的保留不重写，只补检查并照常返回；不完整的在原页上补完。\n' +
    `并行说明：本批一共建这几张图：${allNames.join('、')}，别的图由别的 Agent 同时在建，你只写自己这一张。` +
    '你把某条成员写进「相邻但出界」、并建议归到本批另一张图时，照常写，同时在返回的 handoffs 里列出（论断名、建议归到哪张图）。' +
    '不落位、不移动文件、不设 belongs_to、不回填关系、不写 log。' + HALT +
    '返回 maps 一项：名称、页面路径、各链（链名、成员数、解释的问题）、handoffs、盲区、没过的检查项。',
    { label: `建图 ${i + 1}/${bins.length}：${b.maps.map(m => m.name).join('、')}`, phase: '建图', schema: MAPS })))
  const built = []
  bins.forEach((b, i) => {
    const got = (results[i] && results[i].maps) || []
    b.maps.forEach(m => built.push(got.find(x => x.name === m.name) || { name: m.name, failed: true }))
  })

  phase('核对')
  const check = await run('scan',
    `运行 ${BT}python -X utf8 .claude/scripts/pipeline_check.py --dir "${dir}" --maps ${MAPS_FILE}${BT}，只读。` +
    '原样返回它输出的 JSON 里的 missed、orphans、multi、unresolved、broken_links、frame、blocking，每项一条写成一行字符串。',
    { label: '建图后核对', phase: '核对', schema: { type: 'object', properties: {
      missed: STR_LIST, orphans: STR_LIST, multi: STR_LIST, unresolved: STR_LIST, broken_links: STR_LIST,
      frame: STR_LIST, blocking: { type: 'boolean' } }, required: ['blocking'] } })

  return { stage: 'build', dir, preflight: checked, frame_written: plan.frame_written,
    rulings_added: plan.rulings_added || [],
    needs_user: plan.needs_user, maps: built, check,
    next: '把各图和核对结果交给用户读；核对有漏收或无主论断时先请用户定归属。用户确认后把原话作为 decisions、提案目录作为 dir 传给 stage=place，要改的图带 domains 重跑 stage=build' }
}

// ───────── 第三段：用户确认地图之后，落位、回填（整理稿不动） ─────────
async function place() {
  if (!a.decisions || !a.overviews) throw new Error('stage=place 需要 args.overviews（确认的地图名）和 args.decisions（用户确认原话）')
  const checked = await preflight(['place', 'backfill'])
  const confirmed = `用户确认的地图：${JSON.stringify(a.overviews)}。用户原话：\n"""\n${a.decisions}\n"""\n`
  const precheck = a.dir
    ? `先运行 ${BT}python -X utf8 .claude/scripts/pipeline_check.py --dir "${slashDir(a.dir)}" --maps ${STAGING}build/maps-all.json --only ` +
      a.overviews.map(n => `"${n}"`).join(' ') + '`。blocking 为 true 时不落位，把 missed、orphans、unresolved 列进 needs_user 返回；' +
      'multi 是合法的多归属，照常落位。\n'
    : ''
  phase('落位')
  const placed = await run('place', confirmed + precheck +
    '按 .claude/skills/overview/SKILL.md「落位」执行，只处理上面这几张图的成员表；整理稿不动。' +
    '用户原话里有不确认或要改的图，那张图不落位，列进 needs_user。' +
    '返回写了归属的论断数、冲突项。',
    { label: '落位', phase: '落位', schema: { type: 'object', properties: {
      assertions_placed: { type: 'number' }, conflicts: STR_LIST, needs_user: STR_LIST },
      required: ['assertions_placed'] } })
  if (!placed.assertions_placed && placed.needs_user && placed.needs_user.length)
    return { stage: 'place', preflight: checked, placed, next: '落位前核对没过或有待确认项，先交给用户' }

  phase('回填')
  const filled = await run('backfill', confirmed +
    '这几张图已经落位。按 .claude/skills/overview/SKILL.md「回填关系」回填 ## 关联断言，再按「收尾」追加 log、' +
    '依次运行 sync_member_props.py、build_index.py 和 lint.py。log 一条写清这次落位的论断数和回填的关系数。' +
    '「收尾」里 frame.md 的分段问答和涌现候选要用户确认，只写进 needs_user，这两节不写 frame.md；进门内容按「收尾」直接更新。' +
    '最后运行 `python -X utf8 .claude/scripts/pipeline_prep.py status --all`，原样报告不是 processed 的整理稿。' + HALT + DELEGATE +
    '返回回填的关系数、lint 总体结果、本次造成的红黄灯、不是 processed 的整理稿。',
    { label: '回填与收尾', phase: '回填', schema: { type: 'object', properties: {
      relations: { type: 'number' }, lint: { type: 'string' }, new_issues: STR_LIST, not_processed: STR_LIST,
      needs_user: STR_LIST }, required: ['relations', 'lint'] } })
  return { stage: 'place', preflight: checked, placed, filled, next: '可以提示用户运行 /concept' }
}

if (stage === 'propose') return await propose()
if (stage === 'build') return await build()
if (stage === 'place') return await place()
throw new Error(`未知的 stage：${stage}，只能是 propose、build、place`)
