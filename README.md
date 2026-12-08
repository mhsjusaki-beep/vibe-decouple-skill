# Vibe Decouple Skill

> **不限语言的 Vibe Coding 救火与无痛解耦 Agent Skill**  
> 专为“用轻量模型快速堆出来的大程序，现在耦合度高、越改越乱、修 A 出 B”的场景设计。

兼容 **Antigravity**、**Claude Code**、**Cursor**、**Codex** 等遵循 `SKILL.md` 开放规范的 AI 编程助手。

---

## 为什么需要这个 Skill？

用 AI 做 Vibe Coding 时，产出速度极快，但如果没有定期架构审阅，很容易掉进“**高耦合屎山陷阱**”：
- 修完 Bug A，莫名其妙冒出 Bug B；
- 一个文件动辄上千行，全局变量到处飞，纯逻辑和 UI / I/O 混在一起；
- 自己看不懂全部底层代码，不敢让 AI 直接大动干戈怕越改越崩。

**Vibe Decouple** 把软件工程里最管用的解耦套路固化成一个可重复调用的 Skill：

1. **铁律：默认只读不改码** —— 未经你批准方案前，绝不碰任何业务代码。
2. **先跑脚本再看代码** —— 内置零依赖通用静态扫描脚本（`scan_metrics.py`），1 秒摸清超长文件、超长函数、循环依赖、全局状态和重复代码块。
3. **三件必做诊断 + 白话解释**：
   - 梳理完整**数据流向**（输入 → 核心处理 → 状态 → 输出，附 Mermaid 流程图与白话总结）；
   - 揪出隐藏的**强耦合点**（逐项对照 7 大耦合坏味道清单，标明文件行号与“修 A 出 B”原因）；
   - 输出**按风险从低到高排序的无痛拆分计划**（先拆纯配置/纯工具，最后动全局状态和入口）。
4. **先测后拆 + 防退化沉淀** —— 批准后再按步骤“一次只拆一步 + 一拆一测”，收尾自动沉淀架构文档、任务清单与 AI 操作红线（`AGENTS.md` / `GEMINI.md`），防止后续用轻量模型继续迭代时再次腐化。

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
        │   ├── coupling-checklist.md       # 7 大跨语言强耦合审计清单
        │   └── report-template.md          # 标准化体检报告 & 防退化三文档模板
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
