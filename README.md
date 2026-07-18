# 每天听本书

一个面向 Codex 的中文听书稿生成 Skill。用户只需提供书名，它会先核验必要资料，再输出一篇有故事感、信息密度高、适合直接朗读或 TTS 的长篇中文逐字稿。

## 主要能力

- 将小说、历史传记、商业经济、自然科学、社会科学、哲学心理等书籍转化为连贯听书稿
- 默认生成约 6900 至 10600 个中文字符，兼顾完整度和收听节奏
- 使用自然段和口语化表达，不输出表格、网址、引用列表或复杂排版符号
- 在生成前核验书籍身份、核心论点、关键情节或时间线，降低事实错误和虚构细节风险
- 单次执行设置 8 分钟硬上限，并通过分块写作和自动检查保证按时交付完整正文

## 安装

克隆仓库后，在 PowerShell 中运行：

```powershell
.\src\install_skill.ps1
```

脚本会把 Skill 安装到：

```text
C:\Users\你的用户名\.codex\skills\daily-bookcast
```

如果设置了 `CODEX_HOME`，安装脚本会自动使用 `$env:CODEX_HOME\skills`。

安装完成后，请新建一个 Codex 任务或重新加载 Skill 列表。

## 使用

在 Codex 中选择“每天听本书”，或者显式调用：

```text
$daily-bookcast 《思考，快与慢》
```

也可以直接提出自然语言请求，例如：

```text
请把《万历十五年》写成一篇适合直接收听的中文听书稿。
```

最终回复只交付听书稿正文，不展示研究过程、评分或内部检查信息。

## 项目结构

```text
skills/daily-bookcast/   Skill 本体、写作规范、核验规则和检查脚本
src/install_skill.ps1    Windows 安装脚本
tests/                   自动化测试与评估工具
```

## 开发与验证

Skill 运行时只依赖 Python 标准库。开发测试需要 Python 3.11 或更高版本。

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m ruff check .
```

如果本机安装了 Codex 自带的 `skill-creator`，还可以运行官方结构校验：

```powershell
$env:PYTHONUTF8 = '1'
python "$env:USERPROFILE\.codex\skills\.system\skill-creator\scripts\quick_validate.py" skills\daily-bookcast
```

当前版本已通过 43 项自动化测试和六类书籍盲测；六篇正式验收稿均在 480 秒内生成，并通过格式、事实与完整度门槛。

## 内容与安全边界

- 只使用合法可访问的资料做事实核验，不绕过付费墙，不使用盗版全文
- 不把参考稿、测试答案或私人听书稿硬编码进 Skill
- 生成内容是对书籍核心内容的转述与评论，不替代原著
- 对版本差异、争议观点和无法可靠核实的细节保持明确边界

## 许可证

本项目采用 MIT License，详见 [LICENSE](LICENSE)。
