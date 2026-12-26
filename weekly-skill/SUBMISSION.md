# SUBMISSION — `weekly-skill`：面向「学术 PPT 生成与编辑」的可核验技能包

本提交物是一个可安装的 Skill 包（根目录 `SKILL.md`，`name: weekly-skill`），安装到
`/skills/weekly-skill` 后由 `python3 <skill>/scripts/slideskill.py …` 驱动。它在
64 次模型请求 / 900 s / 16384 tokens 的预算内，把 `/input` 的真实材料（论文 PDF、笔记、
表格、目标模板或起始演示稿、workorder）转成**可编辑、继承模板、证据可追溯、带版本与
变更记录**的 `presentation.pptx`、真实 PDF、预览 PNG，以及满足输出契约的 `result.json`。
本文件按要求说明「好任务 / 好作品 / 好效果」。

---

## 一、好任务：任务理解与选题判断

### 1.1 任务是什么

任务 `ppt-6ad93034` 属于 **Skill 编写**类挑战：评测方把提交的技能包安装到
`/skills/weekly-skill`，用官方 DeepSeek Harness 在 3 个固定用例上各跑 3 次（有/无技能），
再由外部 Harbor 校验器对照任务陈述检查产物。硬约束可归为四类：

1. **输入契约**：`/input/case.json`、`task.md`、`material.json`、`artifacts/slide-workorder.json`、
   真实的 `target-template.pptx` 或 `editing/adaptation starting-deck.pptx`、论文 PDF 及材料；
   `/app/work` 工作，`/app/output` 交付。
2. **交付契约**：可编辑的 `presentation.pptx`、真实导出的 PDF、计划/主张-来源/时间/变更记录、
   含全部 `output_contract` 根字段的 `result.json`（默认 7 个：`case_id, status, editable_source,
   export_artifact, content_map, compliance_checks, exceptions`），并如实标注不确定性与限制。
3. **评测约束**：提交物仅文本文件（≤50 个、每个 ≤500 KB、总计 ≤2 MB、无符号链接），不含
   pptx/pdf 二进制与预置答案；原生 trace 由平台记录，本包另附 conversation-record 轨迹
   `trace/trace.jsonl` 通过 `--trace` 提交（不放进 `outputs/`）。
4. **双重场景**：`build`（按模板新建）与 `edit/adapt`（在起始稿上修订；adapt 若给出不同的目标
   模板则在目标模板上重建），含中文/英文与 4:3/16:9 画幅。

### 1.2 为什么值得做

- **可核验性不是「写得像」**：幻灯片上的数字必须能在其引用的证据里找到，引用要能定位原文。
- **编辑场景的状态保持**：保留母版/版式/主题的前提下只改目标页，锁定页与 `keep` 页保持不变，
  并留下可核对的变更记录与可回滚版本。
- **确定性工具链与诚实降级**：LibreOffice、字体、PDF 文本层可能缺席或被替换；技能必须检测、
  记录并如实降级，而不是伪造 PDF 或隐藏失败。
- **预算**：约 10 次壳调用闭环，机械环节由确定性脚本承担，模型只做判断与写作。
- **与参考技能的关系**：题目随附 `academic-ppt-cn`（设计指南与静态 QA 很强，偏向设计工作室
  流程，缺运行时契约、证据映射、数字审计、PDF 文本保真校验、页级版本 diff/回滚，并依赖
  Node 与自带二进制模板）。本包保留其设计/QA 智慧（CJK 排版与宽度意识、证据资产与可见文本
  过滤规则、`qa_pptx.py` 静态 QA 改编、`suggest_roles` 叙事预设），补齐可核验、可版本化的
  工程闭环；提交包为纯文本，不携带二进制资产（运行依赖 Python 包与可选 LibreOffice）。

### 1.3 好任务的标准（自我验收）

1. 零人工干预完成 build 与 edit/adapt 链路，产物可打开、可编辑、可导出。
2. 可见数字（含原生表格单元格与 `edit.ops` 文本）可审计；每条主张映射到证据 id 与原文定位；
   无法核验的内容显式列出。
3. 每次构建生成页级差异、快照与变更记录，可回滚并重新导出。
4. workorder 指令逐条映射；未执行或 `not_applicable` 的指令使结果如实为 `partial`。
5. 工具缺失时给出明确异常码、`partial` 状态与限制说明；`doctor / selftest / check-package /
   audit` 四个自检入口可用。

---

## 二、好作品：技能包的内容与工程实现

### 2.1 包结构（全部为 UTF-8 文本，约 0.8 MB，32 个文件）

```
weekly-skill/
├── SKILL.md                      # 入口：运行契约、黄金规则、快路径、计划写法、编辑语义、检查项、降级
├── SUBMISSION.md                 # 本文件
├── README.md  CHANGELOG.md  LICENSES.md  manifest.json
├── scripts/
│   ├── slideskill.py             # 单一 CLI：19 个子命令
│   ├── local_baseline.py         # 本地朴素基线（仅用于同一 `audit` 尺度的回归对照）
│   └── sslib/
│       ├── core.py               # IO/哈希/时间线/异常/数字抽取/文本宽度/工具探测/frontmatter 校验
│       ├── intake.py             # 输入发现、契约解释、模板/起始稿画像、资产选择
│       ├── evidence.py           # PDF/文本/表格/图片 → 证据单元、图资产、表资产、outline
│       ├── plan.py               # 计划规范化（保 `_provided`）、校验（证据+数字审计+表格）、骨架、抽取式基线
│       ├── deck.py               # python-pptx 构建与就地编辑、adapt 在目标模板上重建
│       ├── static_qa.py          # 改编自参考技能 qa_pptx.py 的静态包 QA（33 类问题码）
│       ├── versioning.py         # 页级指纹、diff、快照、变更记录、回滚
│       ├── render.py             # LibreOffice 导出、外部 PDF 接管、PNG 预览/拼图、PDF 检查
│       ├── finalize.py           # 23 项合规检查 + result.json/记录/交付说明组装
│       └── selftest.py           # 合成端到端测试（A–H 共 103 断言）
├── references/                   # 9 篇：运行契约、工作流、计划 schema、证据与数字审计、设计规则、
│                                 # QA 与合规、故障手册、评测映射、创新与边界
└── examples/                     # 合成自测产生的真实 build 计划、稀疏 edit 计划、裁剪版 result.json
```

### 2.2 关键机制

1. **输入解释可追溯**（`intake.py`）：按「workorder → case.json → task.md → 默认」解释模式、页数、
   语言、受众、模板/起始稿、锁定页与逐页指令，每个字段在 `case_brief.json` 记录 `*_source`。
   键名匹配对大小写与分隔符不敏感（`desired_slide_count` 等主字段可被识别）。仅已知元数据文件名与
   `environment/` 不进入证据索引，`artifacts/` 下其它材料仍作来源。`output_contract` 支持列表或
   字典形式。存在多个 pptx 时按名称线索回退，并可用 `--template/--starting-deck` 覆盖。
2. **证据索引**（`evidence.py`）：PDF 按页段落/标题/图表标题切分为 `E-S1-P4-02` 单元，记录页码/
   行号/章节/bbox/数字词表；CSV/XLSX 生成 `DATA-…`（表头+行）；PDF 表格生成 `TAB-…`；图从
   PDF 区域或嵌入图提取为 `FIG-…` 并标注 `method`、`redrawable`、`redraw_reason`；另生成
   `outline.md` 导航。
3. **计划与数字审计**（`plan.py`）：`slide_plan.json` 是唯一事实来源。校验覆盖页数/角色序列、
   文本宽度预算、证据 id、图表策略、编辑范围与锁定页、指令映射、可见文本过滤、语言一致性；
   `effective_bullets` 让验证/审计/构建/`content_map` 共用去重后的实际内容；数字审计把可见文本、
   **原生表格单元格**（数据表按 `figure_index.data_tables` 解析；内联表按本页证据）与 `edit.ops`
   替换文本中的数字 token 归一化后与「本页引用证据 + 元数据 + 显式派生/豁免」比对；任何不匹配
   都是错误。编辑模式只应用 `_provided` 字段，稀疏计划在 `finalize`/`rollback` 后保持稀疏。
4. **构建与编辑**（`deck.py`）：构建模式移除模板示例页（保留母版/版式/主题/页面尺寸），按占位符
   几何计算标题区、主张带、提示带、图文分栏与页脚/页码区，生成 `TITLE_* / CLAIM_* / CALLOUT_* /
   BODY_* / FIGURE_* / CAPTION_* / TABLE_* / FOOTER_* / PAGE_NUMBER_*` 命名；图片等比 contain-fit
   永不裁切，字幕保持源标签并自动补 `Source: p.5 / 来源：p.5`；备注追加 `—— 证据与定位 ——` 块。
   编辑模式在起始稿上就地改写：`keep` 页不变，`update` 仅修改显式字段（或 `ops`：`set_title /
   replace_text / set_bullets / set_callout / set_notes / delete_shape / replace_picture`），
   图片替换同时处理普通 `Picture` 形状（技能命名的 `FIGURE_` 或该页最大图片）。**adapt 且给出
   不同的目标模板**时，在目标模板上重建全部页（`ADAPT_ON_TARGET_TEMPLATE`），未填字段从起始稿
   对应页取文本，`edit.source_slide` 保留在 `content_map`。
5. **版本、差异与回滚**（`versioning.py`）：每次 build 生成 `versions/vN_presentation.pptx` 快照、
   `vN_plan.json`（保留 `_provided`）及 sha256；每页指纹为「形状文本+表格+图片哈希+裁切+备注」，
   modified 页给出逐形状文本前后对照、增删形状名、图片/备注变化；`change_records.json` 每轮记录
   触发原因、修改页、字段、diff 摘要与可直接执行的 rollback 命令。
6. **导出与渲染检查**（`render.py`）：独立 LibreOffice 用户目录 headless 导出 PDF，PyMuPDF
   （或 poppler 回退）生成逐页 PNG 与拼图；检查页数、页面尺寸（±1.5 pt）、逐段文本保真
   （≥99% 通过、≥85% 警告）、贴边/空白页、PDF 实际字体与主题字体对照；`export_pdf` 还要求
   `render_report.pptx_sha256` 与当前 PPTX 一致，旧 PDF 判 fail（`EXPORT_STALE`）。支持
   `export --pdf-source PATH` 接管外部渲染的 PDF（`engine: external:adopted`）。
7. **合规检查与结果组装**（`finalize.py`）：23 项检查（页数、计划校验、内容地图、证据完整性、
   数字审计、模板继承、页脚页码、备注、图表策略、静态 QA、PDF 导出与哈希、文本保真、溢出/空白、
   字体、预览、编辑范围、workorder 覆盖、可见文本过滤、版本记录、输出契约等）。`workorder_coverage`
   把未映射或 `not_applicable` 的指令判 fail（结果 `partial`），`partial` 判 warn。状态：
   `failed`（无可用 pptx）/`partial`（任一检查失败或缺字段）/`ok`；`finalize` 若异常仍写出
   契约形状的 `partial` `result.json`（`FINALIZE_FALLBACK`）；`all` 在 build 后立即写一份预备
   `result.json` 并按 `SLIDESKILL_BUDGET_SECONDS`（默认 900 s）保护导出。
8. **静态包 QA 的复用与改造**：`static_qa.py` 改编参考技能 `qa_pptx.py`（保留 33 类问题码与
   `group-meeting` 画像），编辑场景做「相对起始稿的新增问题」对比。
9. **自检入口**：`doctor`（能力探测+按需自动 pip 安装）、`selftest`（A–H 共 103 断言）、`audit`
   （任意 deck 的确定性指标）、`check-package`（提交约束与严格 YAML frontmatter）、`status`。

### 2.3 相对参考技能的具体改进（逐项对照）

| 维度 | 参考 `academic-ppt-cn` | 本包 `weekly-skill` |
|---|---|---|
| 运行时契约 | 无 `/input → /work → /output` 显式契约与 `result.json` 字段 | `inspect` 解析真实输入并记录每个判定来源；`finalize` 按 case `output_contract` + 7 个默认根字段自检 |
| 证据与数字 | 强调「证据资产」「可见文本过滤」，无逐数字审计 | 证据单元索引 + 逐页数字审计（含表格单元格与 edit ops；归一化、年份/标签豁免、派生/豁免需理由），不匹配即错误；`claim_source_map` 逐 bullet 映射自身 evidence |
| 模板继承 | 模板 DNA / 路线选择 / 用户确认门 | 硬字段比对（尺寸、`theme.sha256`、母版、主题字体、版式集）；adapt 的不同目标模板作为权威并在其上重建 |
| 编辑与范围保持 | 有修订规则文档，无可验证保持 | 锁定页与 `keep` 页由逐页指纹核对；稀疏 `_provided` 语义可靠；变更记录逐轮可回溯 |
| 版本与回滚 | 无 | 快照 + 页级 diff（逐形状文本前后对照）+ rollback + 版本哈希一致性检查 |
| 导出校验 | 有渲染预览脚本，无 PDF 文本/字体/几何校验 | PDF 页数/尺寸/文本保真/贴边/空白/字体替换/当前 PPTX 哈希匹配，进入合规报告 |
| 结果真实性 | 无统一 `status/exceptions` 语义 | `ok/partial/failed` 与 30+ 异常码；缺 LibreOffice → `EXPORT_TOOL_MISSING` + 渲染检查 `skipped` + `partial`；指令未执行 → `partial` |
| 依赖与体积 | pptxgenjs（Node）+ 9.4 MB 二进制模板 | 纯 Python 脚本 + 文本包；运行依赖 python-pptx/PyMuPDF/Pillow（缺失自动尝试安装）与可选 LibreOffice |
| 预算适配 | 多轮设计确认与图像生成路线 | 约 10 次壳调用闭环；`all` 一条命令完成；`auto-plan` 仅作零读数兜底并诚实标 `partial`（如有未执行指令） |
| 自检与评测 | preflight / verify_final_qa 等脚本各自为政 | 统一 `selftest`（103 断言）、`audit`、`check-package`、`status` |
| 文档 | 30 篇设计规则参考 | 9 篇运行/工程参考 + 例子，规则与检查项一一对应 |

### 2.4 合规与提交约束

- 包内仅 UTF-8 文本文件（.md/.py/.json），无 pptx/pdf/docx/png/zip；无符号链接；无凭据。
- 未内置任何针对评测用例的答案或硬编码内容；`examples/` 是合成自测产物并已标注。
- **`GITHUB_URL.txt` 已包含**：公开仓库 `https://github.com/yky1427789279-glitch/weekly-skill`（账号 `yky1427789279-glitch`，公开仓库，`repo/` 内容通过 GitHub REST API 上传，未使用 git 二进制，也未写入任何令牌）。
- 运行轨迹 `trace/trace.jsonl`（conversation-record JSONL，由真实执行步骤整理）通过
  `playground trace validate`（`valid: true`），作为 `--trace` 参数单独提交，**不放进
  `outputs/`**：平台预检把 `outputs/` 当作 Skill 资源目录，`.jsonl` 会被判为
  「unsupported Skill resource: trace.jsonl」（该错误曾使一次提交在预检被拒、不扣次数）。

---

## 三、好效果：可验证的结果、边界与风险

### 3.1 已实测的结果（合成端到端自测）

环境：Windows / Python 3.12 / python-pptx 1.0.2 / PyMuPDF / Pillow / LibreOffice 26.8 / poppler。
`python3 scripts/slideskill.py selftest` → **103/103 断言通过**（LibreOffice 可用；无导出器路径
另行断言）：

| 用例 | 输入 | 实测结果 |
|---|---|---|
| A 构建（英文） | 合成 6 页 PDF（正文+嵌入图+表题）+ CSV 数据表，4:3 模板 | 7 页；`status=ok`；合规 22 pass / 0 warn / 0 fail / 1 skipped；`workorder_coverage` 3/3 applied；数字审计 16/16；PDF 7 页；文本保真 26/26；模板继承硬字段通过 |
| B 编辑（中文标题） | 以 A 的输出为起始稿，锁定第 1、7 页，第二轮累计修改第 2、3 页 | 7 页；锁定页与 `keep` 页指纹不变；v2 diff = 1 页 modified；`rollback --version v1` 后 sha256 与 v1 快照一致；`export_artifact.exists=true` 且 `DELIVERY_NOTES.md` 不再误报 PDF 缺失 |
| C 构建（中文、无模板） | 中文笔记 md，6 页，不提供模板 | 生成中性 16:9 模板并声明 `TEMPLATE_MISSING`；标题单句、要点 ≤66 宽度单位；`status=ok`（21 pass / 0 warn / 2 skipped）；数字审计 17/17；`export --pdf-source` 接管外部 PDF 后仍 `ok`（文本保真 12/12） |
| D 入口变体与双栏 PDF | `action: keep`、`锁定/不改` 措辞、未识别 workorder 键、英文无语言字段、`editing/` 起始稿无显式模式；合成双栏 PDF | 锁定 [1,5]、第 3 页不误锁；未识别键列出；`language=en`；`mode=edit` 推断；左栏先于右栏；图框 x1=264 在中缝 297.5 之内 |
| E 技能加载契约 | 严格 YAML 解析 `SKILL.md` frontmatter，并喂入 1.1.0 的 `Commands: ...` 平铺标量、599 字描述、`>-` 折叠块 | 打包的 `SKILL.md` 解析通过（description 390 字）；1.1.0 写法 `ScannerError`；599 字被拒；折叠块被接受 |
| F 本地朴素基线对照 | 同一合成输入：`local_baseline.py` 默认模板直灌原文（无笔记/主张/证据/审计），两边用同一 `audit` 度量 | 基线 5 页：笔记 0/5、主张带 0、尺寸与模板不一致；技能 7 页：笔记 7/7、主张带 5、模板指纹相等、计划校验 0 errors、数字审计 16/16 |
| G 正确性回归 | workorder-only `desired_slide_count: 5`；带 `extra_field` 的 `output_contract`；稀疏 edit 计划重跑 finalize；自动 edit 改标题；内联表数字 `12.3` 不在证据；被篡改的 `render_report.pptx_sha256`；方法/结论各 3 条要点的计划 | 页数 5 来自 workorder；`extra_field` 以 `null` 出现且 `output_contract` pass；`_provided` 保持稀疏；只改标题不清空正文/封面；`plan.unmatched_number` 命中 `table.rows[1][1]`，`finalize` 不崩且 `human_review.unmatched_numbers` 非空、`partial`；旧 PDF 被拒；方法/结论页渲染出 6 个可编辑 `CARD_*` 卡片（`STEP`/`KEY`） |
| H adapt-on-template | 起始稿 = A（置于 `adaptation/`）+ 不同的 4:3 `target-template.pptx`，`mode: adapt` | 以目标模板为权威重建（`build_template_profile` 指纹 == 模板）；标题/claims/bullets/notes/角色与图 `ADAPT-FIG-5` 全部随迁，从起始备注恢复仍有效的证据 id；`template_inheritance` pass、`edit_scope_preservation` pass（adapt 重建） |

无 LibreOffice 时的降级同样实测：`export` 记录 `EXPORT_TOOL_MISSING`，
`export_artifact.exists=false`，渲染检查 `skipped`，`status=partial`。预览拼图与单页 PNG
已目检：主张带与正文不重叠、图片等比不裁切、字幕含 `Source: p.5`、页码位于模板页码区。

### 3.2 如何复核

```bash
python3 <skill>/scripts/slideskill.py selftest            # 合成端到端，103 断言
python3 <skill>/scripts/slideskill.py check-package       # 提交约束 + 严格 YAML frontmatter
python3 <skill>/scripts/slideskill.py doctor              # 能力探测与降级判定
python3 <skill>/scripts/local_baseline.py --work /app/work --out /tmp/baseline   # 朴素基线
python3 <skill>/scripts/slideskill.py audit --pptx /tmp/baseline/baseline.pptx \
    --template /input/target-template.pptx --work /app/work --report /tmp/audit_base.json
python3 <skill>/scripts/slideskill.py audit --pptx /app/output/presentation.pptx \
    --plan /app/work/slide_plan.json --pdf /app/output/presentation.pdf \
    --template /input/target-template.pptx --work /app/work --report /tmp/audit.json
```

`result.json.compliance_checks` 每项带 `status/expected/actual/detail`；`claim_source_map.json`
每条带证据 id、定位与原文摘录；`versions.json` + `versions/diff_*.json` + `change_records.json`
构成「改了什么—为什么—怎么回滚」链条。

### 3.3 边界与风险（如实声明）

1. **未在真实评测用例与评测镜像上运行**：本机没有固定 3 个用例与评测镜像；端到端验证基于合成
   材料，本地基线（`local_baseline.py`）不是平台官方基线 Agent，不构成质量/效率增益的证明；
   平台会做正式对照。双栏版面已用几何检测（按栏排序、图/表带限制在题注栏），跨页大图、旋转页、
   纯图形页等极端版面仍可能触发 `_page_columns` 误判并退化为原排序；扫描页无文本走
   `PDF_TEXT_EMPTY`。
2. **PDF 文本保真与字体检查依赖 LibreOffice + PyMuPDF/poppler**：若镜像只有 `office-renderer`
   工具，用 `export --pdf-source` 接管外部渲染 PDF 后走同一检查；字体别名不同可能使 `render_fonts`
   给 warn；1 pt 贴边阈值可能对某些模板偏严。两者都是可读的 warn/fail 明悉，不会伪造通过。
3. **视觉审美不由自动检查保证**：几何、文本保真、字体、图片存在与裁切、静态 QA 可自动检查；
   版式美观与否仍需查看预览 PNG（无图像工具时在 `uncertainty` 声明未目检）。
4. **抽取式基线不是高质量叙事**：`auto-plan` 复用原文句子，中文按 `。！？；` 分句、标题按框
   自动缩号；它只是兜底，且当 workorder 指令无法关键词匹配时会使结果如实为 `partial`。真实
   质量取决于 Agent 按 `SKILL.md` 与 schema 重写计划。
5. **数字审计的边界**：它证明「幻灯片上的数字出现在本页引用的证据文本里」，不证明解读正确或
   引用最优；豁免与派生数字需带 `reason`/`formula`/`evidence` 并列入
   `human_review.exempted_numbers`；`claim_source_map` 的 `cited` 只表示「已挂证据 id 且给出支撑
   句」，`cited_low_overlap` 标出词面重叠 <25% 的 bullet，语义蕴含仍需人工判断。
6. **`GITHUB_URL.txt` 已提供**：公开仓库 `https://github.com/yky1427789279-glitch/weekly-skill`；仓库含 `weekly-skill/`（2.0.1 包）、`cases/`（三个公开代理案例）、`RESULTS.md`、README、LICENSE 与 `.github/workflows/ci.yml`（GitHub Actions：安装依赖 + LibreOffice，运行 selftest 103 断言、`check-package`、代理 build case）。

### 3.4 版本演进与评测记录（简）

- **v1.1.0 → v1.1.1**：首次提交因把 `trace.jsonl` 放进 `outputs/` 被预检拒绝（不扣次数）；移出后
  attempt `181553` 得 0 分，定位为 `SKILL.md` frontmatter 的平铺标量 `Commands: …` 触发
  `ScannerError`，改为 `>-` 折叠块并新增严格 frontmatter 校验；attempt `181650` 得 **63/100**。
- **v1.2.0**：CJK 分句、长标题自动缩号、`export --pdf-source` 接管外部 PDF、本地朴素基线与
  `audit` 修复；attempt `181728` 得 **62/100**。
- **v1.2.1**：自动计划正文补充要点、`references/innovation-and-boundaries.md`；attempt `181769`
  得 **64/100**。三次评语均为通用模板（「Solid — refine for a more complete and rigorous
  solution」），评分日志非挑战所有者不可读（403）。63/62/64 表明小幅文案/版式改动在 ±1 波动内，
  瓶颈更可能在任务指令覆盖、编辑保真、审计可信度等结构性问题。
- **v1.3.0**：按代码级审查修复以下已复现缺陷（详见 `CHANGELOG.md`）：
  ① workorder 主键 `desired_slide_count` 因键名归一化不匹配而读不到；
  ② 编辑计划经一次规范化后把注入默认值误当显式修改，只改标题会清空正文/图/备注；
  ③ `auto-plan` build 把全部指令标 `not_applicable` 却仍能 `ok`；
  ④ `numeric.unmatched` 为整数时 `finalize` 崩溃、可能没有 `result.json`；
  ⑤ 数字审计未覆盖表格单元格与 edit ops，`claim_source_map` 用整页证据池而非 bullet 自身证据，
     非锁定 `keep` 页变化不报错，`theme_sha256` 比较了不存在的顶层字段，旧 PDF 未绑定当前 PPTX
     哈希，成功 PDF 被交付说明写成「NOT produced」；
  ⑥ adapt 存在不同目标模板时仍以起始稿为权威，未在目标模板上重建。
  对应新增回归 selftest G/H，断言 78 → **100/100**；文档与 `manifest.json` 同步至 1.3.0。
- **v2.0.0（成稿质量重构）**：针对自测成稿暴露的"检查全绿但页面空/主线散"问题：
  ① 统一 `effective_bullets` 视图，验证/数字审计/构建/`content_map` 共用去重后的实际内容，重复 bullet 报 `plan.bullet_duplicate_removed`，`content_map_completeness` 新增"计划文本必须真的出现在成稿页面上"（`missing_rendered` 判 fail）；
  ② 方法/结论页 2–4 条纯文本要点渲染为可编辑 `STEP/KEY` 卡片，结果页图表占 58–62% 宽度，claim 字号低于标题；
  ③ 自动计划的要点池按章节 + 指标关键词 + 图题重合度排序、跨页不复用句子，讲稿改为"结论 + 支撑点 + 证据定位 + 过渡"；证据抽取修正把带数字的正文句误判为章节标题的问题；
  ④ `prepare` 即写 result 骨架（result-first），`result.json` 增加紧凑 `slides[]`，`content_map` 增加 `bullets[]`/`notes_talk`；备注检查只计 `—— 证据与定位 ——` 之前的讲稿；
  ⑤ `replace_text` 在 run 内替换并保留匹配外格式；adapt 在目标模板重建时随迁标题/副标题/claim/要点/备注/角色/图片（`ADAPT-FIG-<n>`）并回填证据 id；
  ⑥ selftest 新增骨架、角色卡片、adapt 内容随迁断言，100 → **103/103**；`SKILL.md` 重写为 result-first 7 步主路径与角色/讲稿规则。
- **v2.0.1（本地 dsh A/B 回归修复）**：用本机 DeepSeek Harness 0.2.1-rc.2（隔离 `DSH_HOME`、headless、unisound `u2-flash` / SCNet `SCNet-Max`）在 3 个公开代理案例上跑了真 Agent A/B（每格 1 次，非官方隐藏集）：
  - skill 条件 3/3 交付 `presentation.pptx` + 真实 PDF + `result.json`（`status=ok`，22 项检查通过；build/edit/adapt 分别 46/—/— 次工具调用量级、v2 目检修正、adapt 图随迁与数字 23/23）；
  - base 条件 3/3 只交付 PPTX（build 另附 notes，adapt 另附报告/contact sheet），无 PDF、无 `result.json`，且耗时 10–15 分钟（build 144 步超时后恢复；base edit 560 事件；base adapt 581 事件）；
  - A/B 发现：代理 fixture 的 `figure_source.png` 印 72/81/86/91 与 CSV 72.0/84.1/91.4/94.0 冲突，base build 发现并按 CSV 重绘，skill 未审图内数字；已在 `SKILL.md` 加入"图内标签与证据冲突时重绘/弃用并记录"规则，并在 `repo/RESULTS.md` 如实披露为局限。
  - 修复 edit 模式 `content_map`/`slides[]` 的 `bullets` 为空（从成稿 deck 的 BODY 段落回填），selftest 仍 103/103；`core.version` → 2.0.1。
- GitHub 公开链接（+5 分）：已写入 `GITHUB_URL.txt` → `https://github.com/yky1427789279-glitch/weekly-skill`（公开仓库，56 个文件全部上传：`weekly-skill/` 2.0.1、`cases/` 三个公开代理案例、`RESULTS.md`、`README.md`、`LICENSE`、`.github/workflows/ci.yml`）。
