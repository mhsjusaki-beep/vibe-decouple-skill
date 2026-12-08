# Vibe Decouple Skill

> **不限语言的 Vibe Coding 救火与无痛解耦 Agent Skill**  
> 专为“用轻量模型快速堆出来的大程序，现在耦合度高、越改越乱、修 A 出 B”的场景设计。

兼容 **Antigravity**、**Claude Code**、**Cursor**、**Codex** 等遵循 `SKILL.md` 开放规范的 AI 编程助手。

---

## 为什么需要这个 Skill？

用 AI 做 Vibe Coding 时，产出速度极快；但如果缺少定期架构审阅，项目很容易掉进“**高耦合屎山陷阱**”：
- 修完 Bug A，莫名其妙冒出 Bug B；
- 一个文件动辄上千行，全局变量到处飞，纯逻辑和 UI / I/O 混在一起；
- 自己看不懂全部底层代码，怕越改越崩，不敢让 AI 直接大动干戈。

**Vibe Decouple（v1.1）** 把软件工程里最管用的解耦与防退化套路，固化成了一套可重复调用的 Skill：

1. **铁律：默认只读 + 反过度抽象** —— 未经你批准，绝不修改任何业务代码；同时严守克制边界，不为假想的未来预抽象，也不为了 DRY 硬合并不同业务。
2. **先读既有契约，再跑静态扫描** —— 优先读取项目已有的 `AGENTS.md` / `invariants.md` / `design-philosophy.md` / `adr/` 作为最高裁决标准，再运行内置的通用静态扫描脚本（`scan_metrics.py`，零外部依赖），1 秒摸清超长文件、超长函数、循环依赖、全局状态和重复代码块。
3. **三件必做诊断 + 白话解释**：
   - 梳理完整**数据流向**（输入 → 核心处理 → 状态 → 输出，附 Mermaid 流程图与白话总结）；
   - 对照跨语言耦合清单，逐项排查 **9 类高频强耦合问题**（含外部平台渗入、配置与凭据散落等），标明文件行号与“修 A 出 B”的原因；
   - 输出**按风险从低到高排序的无痛拆分计划**（先拆纯配置与纯工具，最后通过并行小步迁移处理全局状态、瘦身主入口；每步附“改哪里 / 不影响哪里 / 怎么验证 / 怎么回滚”四问标尺）。
4. **先建安全网 + 防退化资产沉淀** —— 方案批准后先打回滚基线，严格做到“一次只拆一步、一拆一测”；收尾自动沉淀架构文档、极简 ADR 与 `AGENTS.md` 红线，并按需生成 30~50 行的**可执行边界检查脚本（Contract Check）**，从机制上防止后续用轻量模型迭代时代码再次退化成屎山。

---

## 目录结构

```text
vibe-decouple-skill/
├── README.md
├── LICENSE
└── skills/
    └── vibe-decouple/
        ├── SKILL.md                        # 主工作流与核心铁律
        ├── references/
        │   ├── coupling-checklist.md       # 跨语言强耦合审计清单（9 类高频问题）
        │   └── report-template.md          # 标准化体检报告 & 防退化资产包模板（含 ADR / Contract Check）
        └── scripts/
            └── scan_metrics.py             # 零依赖通用静态体检脚本（Python 3.8+）
```

---

## 安装方式

先克隆本仓库：

```bash
git clone https://github.com/mhsjusaki-beep/vibe-decouple-skill.git
cd vibe-decouple-skill
```

### 方式 1：Antigravity（全局生效，所有项目通用）

将 `skills/vibe-decouple` 复制到全局配置目录：

- **Windows (PowerShell)**：
  ```powershell
  Copy-Item -Recurse -Force ".\skills\vibe-decouple" "$env:USERPROFILE\.gemini\config\skills\vibe-decouple"
  ```
- **macOS / Linux**：
  ```bash
  mkdir -p ~/.gemini/config/skills
  cp -r ./skills/vibe-decouple ~/.gemini/config/skills/vibe-decouple
  ```

> 如果只想在单个项目中生效（方便团队 Git 共享），复制到该项目的 `.agents/skills/vibe-decouple/` 即可。

### 方式 2：其他支持 `SKILL.md` 的 AI 工具

将 `skills/vibe-decouple` 目录复制到对应工具的 skills 目录下即可：
- **Claude Code**：`~/.claude/skills/vibe-decouple/` 或 `<项目>/.claude/skills/vibe-decouple/`
- **Cursor**：`~/.cursor/skills/vibe-decouple/` 或 `<项目>/.cursor/skills/vibe-decouple/`
- **Codex**：`~/.agents/skills/vibe-decouple/` 或 `<项目>/.agents/skills/vibe-decouple/`

---

## 如何调用

### 1. 在 AI 对话中直接触发（推荐）

打开你想要体检的项目，直接发类似下面任意一句话即可自动唤醒该 Skill：

> “请用 `vibe-decouple` 对当前项目做一次解耦体检，先不要修改任何代码。”

或者自然表达痛点（会自动根据 Skill 描述触发）：

> “这个项目耦合度太高、越改越乱了，先别改代码，帮我梳理数据流、找出隐藏强耦合点，并给一份无痛重构拆分计划。”

等 AI 输出完体检报告和分步拆分计划并暂停后，你再按节奏回复：
- `“方案没问题，开始执行第 1 步”`
- `“先把这份重构计划保存为 docs/REFACTOR_PLAN.md”`

### 2. 单独运行静态扫描脚本（可选）

你也可以随时在终端单独运行内置的零依赖扫描脚本（支持 Python、JS/TS、Go、Rust、Java、C#、C/C++、PHP、Ruby、Swift、Dart、Vue、Svelte 等）：

```bash
python skills/vibe-decouple/scripts/scan_metrics.py /path/to/your/project
```

常用参数：
- `--max-file-lines 300`：标记超长文件的行数阈值（默认 `300`）
- `--max-func-lines 60`：标记超长函数的行数阈值（默认 `60`）
- `--top 15`：每张榜单展示前 N 项（默认 `15`）
- `--json`：输出原始 JSON 便于二次处理

---

## 许可证

[MIT License](./LICENSE)
