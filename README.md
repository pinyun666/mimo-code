# 🚀 MiMo Code

<p align="center">
  <b>专为小米 MiMo 模型深度优化的多模态终端编程 Agent</b><br>
  支持文本 + 图片理解 · 工具自动调用 · 智能缓存 · 三栏 TUI
</p>

<p align="center">
  <img src="https://img.shields.io/badge/python-3.11+-blue" alt="Python">
  <img src="https://img.shields.io/badge/license-MIT-green" alt="License">
  <img src="https://img.shields.io/badge/model-MiMo--V2.5-orange" alt="Model">
</p>

---

## 为什么选 MiMo Code？

| 对比 | 🤖 MiMo Code | 其他 Agent |
|---|---|---|
| 多模态 | ✅ 截图→代码、手绘→UI、图片对比 | ❌ 大多只支持文本 |
| 模型优化 | 🎯 专为 MiMo MoE 调优的 Prompt 策略 | 🔧 通用 Prompt |
| 缓存系统 | ⚡ Prompt 缓存 + 工具缓存 + 响应缓存 | 🐢 每次重新计算 |
| 界面 | 🖥️ 三栏 TUI（文件树 + 对话 + Todo） | 💬 单栏对话 |
| 编辑审查 | 📝 修改前展示 Diff | ⚠️ 直接覆盖 |

## 快速开始

### 1. 安装

```bash
# 从 Release 下载 wheel 文件
pip install mimo_code-0.1.0-py3-none-any.whl
```

### 2. 配置 MiMo API

首次启动自动弹出配置页：

```bash
mimo
```

填入 MiMo API Key（按量付费需 `sk-` 开头，Base URL: `https://api.xiaomimimo.com/v1`）

推荐模型：

| 用途 | 模型 |
|---|---|
| 纯文本对话 | `xiaomi/mimo-v2-flash` |
| 图片+文本多模态 | `xiaomi/mimo-v2.5` / `xiaomi/mimo-v2-omni` |

> Token Plan 用户使用 `tp-` 开头的 Key 和专属 Base URL。

### 3. 开始使用

```bash
mimo                    # TUI 三栏界面
mimo --no-tui           # 纯文本 REPL 模式
```

### 4. 卸载

```bash
pip uninstall mimo-code -y
```

## 功能演示

### 多模态图片理解

```
/image screenshot.png
这张UI设计稿有什么问题？
```

Agent 会分析图片内容并回答。

### 代码编辑 + Diff 审查

```
把 config.py 里的 context_window 改成 64000
```

Agent 会自动读取文件 → 展示 Diff → 确认后修改。

### 多步骤任务 + Todo 追踪

```
列出项目结构，然后读 main.py，最后解释它是怎么工作的
```

右侧 Todo 面板会实时显示执行进度。

### 架构图生成

```
画一下这个项目的模块依赖图
```

自动生成 Mermaid 图表。

## 界面布局

```
┌──────────────────────────────────────────────────┐
│              MiMo Code 标题栏                     │
├──────────┬──────────────────────────┬───────────┤
│          │                          │           │
│ 📁 文件树 │     💬 对话面板          │ 📋 Todo   │
│          │                          │           │
│ src/     │  ▸ 你好                  │ ⬜ 读文件  │
│  mimo/   │  你好！我是 MiMo Code     │ 🔄 搜索    │
│   adapter│                          │ ✅ 总结    │
│   agent/ │                          │           │
│   tools/ │                          │           │
│          │                          │           │
├──────────┴──────────────────────────┴───────────┤
│  ▸ 输入问题或指令...                              │
├──────────────────────────────────────────────────┤
│  Ctrl+D 退出 │ Ctrl+L 清除 │ Ctrl+S 保存会话       │
└──────────────────────────────────────────────────┘
```

## 命令参考

| 命令 | 说明 |
|---|---|
| `/help` | 查看帮助 |
| `/setup` | 重新配置 API Key |
| `/image <路径>` | 加载图片（下条消息自动带上） |
| `/save` | 保存当前会话 |
| `/load` | 恢复上次会话 |
| `/clear` | 清除对话 |
| `/tools` | 列出可用工具 |
| `/project` | 显示项目结构 |
| `/cache` | 查看缓存命中率 |

## 快捷键

| 操作 | 快捷键 |
|---|---|
| 退出 | `Ctrl+D` |
| 清除对话 | `Ctrl+L` |
| 保存会话 | `Ctrl+S` |
| 聚焦输入框 | `Esc` |

## 系统要求

- Python 3.11+
- Windows / macOS / Linux
- 终端建议使用 **Windows Terminal**（Win）或 **iTerm2**（Mac）

## 架构

```
src/mimo/
├── main.py            # CLI 入口
├── config.py          # 配置管理
├── adapter/           # MiMo 模型适配层
│   ├── client.py      #   API 客户端（文本+视觉+缓存控制）
│   ├── prompts.py     #   MiMo MoE 优化 Prompt 模板
│   ├── cache.py       #   三层缓存（Prompt/工具/响应）
│   ├── tool_parser.py #   XML 工具调用解析器
│   └── ...
├── agent/             # Agent 核心
│   ├── loop.py        #   多模态感知循环 + 计划审批
│   └── state.py       #   会话状态机
├── tools/             # 工具系统（10 个工具）
│   ├── file_ops.py    #   文件读写/编辑（含 Diff）
│   ├── shell.py       #   Shell 执行
│   ├── search.py      #   代码搜索
│   ├── screenshot.py  #   跨平台截图
│   ├── diagram.py     #   Mermaid 图表生成
│   └── visual_diff.py #   图片差异对比
├── ui/                # Textual TUI
│   ├── app.py         #   三栏布局主界面
│   ├── chat.py        #   流式对话面板
│   ├── file_tree.py   #   文件树面板
│   └── todo_panel.py  #   Todo 进度面板
└── storage/           # SQLite 会话持久化
```

## 开发

```bash
git clone https://github.com/yourname/mimo-code.git
cd mimo-code
pip install -e ".[dev]"
pytest tests/
```

## License

MIT © 2026
