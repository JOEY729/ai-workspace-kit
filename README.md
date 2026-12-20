# AI Workspace Kit

在多台 Mac 上使用同一套 AI 技能。你挑选要分享的文件，提交到自己的 GitHub 私有库。其他 Mac 每 15 分钟检查一次更新，保留已有的同名技能，也可以撤回上一版。

**[用模板创建自己的仓库](https://github.com/JOEY729/ai-workspace-kit/generate)** · [下载示例 ZIP](https://github.com/JOEY729/ai-workspace-kit/archive/refs/heads/main.zip) · [MIT 许可](LICENSE)

支持 macOS。使用 Python 3.9 或更高版本的标准库。自动接收还需要 Git 和 [GitHub CLI](https://cli.github.com/)。离线安装无需 GitHub 账号。

## 先试一个 Skill

下载并解压 ZIP，打开终端，进入解压后的目录。先看一遍脚本，再运行菜单。

```sh
/bin/zsh -f ./开始.command
```

选 **1** 查看会新增哪些入口。回车退出，输入 `y` 才会安装。重新打开 Codex、Claude Code 或 Antigravity 的新会话，尝试以下要求。

> 请用 session-brief 把当前进度整理成一份能带到另一台电脑的交接说明。

示例 [session-brief](skills/session-brief/SKILL.md) 只整理当前对话。它不会传送聊天记录、复制项目文件或迁移正在运行的任务。菜单 **4** 可撤回。

## 让两台 Mac 自动接收

1. 在 GitHub 点 **Use this template → Create a new repository**。Owner 选择自己的个人账号，名称推荐 `my-ai-skills`，选择 **Private**，默认分支用 `main`。只需要创建一次。
2. 在每台 Mac 打开上面的菜单，选 **5**。登录同一个 GitHub 账号，输入你创建的仓库名。如果名称就是 `my-ai-skills`，直接按回车。核对显示的账号和仓库，再输入 `y`。
3. 第一次立即接收。此后，当前 macOS 用户登录且设备在线时，系统每 15 分钟检查一次。更换 GitHub 账号、仓库公开或同名仓库被替换，接收器会停止应用新内容。选 **6** 可停用后台任务。

每台 Mac 同时只绑定一个个人私有库。模板作者没有访问你仓库的权限。工具不上传本地文件，也不要求你将令牌粘贴到配置文件中。只从你信任的仓库接收技能，能往该库写入的人可以改变所有接收设备上的 AI 指令和可用脚本。

## 添加自己的技能

在一台 Mac 上克隆**你自己的私有库**作为编辑目录。若使用上面的默认名称，可以这样做。

```sh
gh repo clone my-ai-skills
cd my-ai-skills
```

把希望共享的技能放到 `skills/` 下，每个目录都要有 `SKILL.md`。名称使用小写字母、数字和短横线。可以放脚本和参考文件。不要放符号链接、私钥、隐藏配置、依赖缓存或登录信息。

```text
skills/
├── session-brief/
│   └── SKILL.md
└── my-skill/
    ├── SKILL.md
    └── references/
        └── example.md
```

用菜单 **7** 或下面第一条命令刷新清单。用自己的目录名替换 `my-skill`，核对差异后再提交。

```sh
python3 -I -B tools/skills.py index
git add -- skills/my-skill skills.sha256
git diff --cached
git commit -m "添加 my-skill"
git push origin main
```

清单包含 `skills/` 下所有技能的文件名和校验值。确保所有计划分享的改动与清单在同一版本中。工具不会主动扫描你的全局技能目录，也不会替你解决两台机器同时提交时的冲突。

## 菜单

| 选项 | 作用 |
| --- | --- |
| 1 | 离线预览并选择是否安装或更新当前目录的技能 |
| 2 | 可选，通过 Homebrew 补装缺少的 Orca、Antigravity、Antigravity IDE、ChatGPT、agy、codex 和 claude。先列清单，再确认 |
| 3 | 可选，预览并安装 Orca 自带的 orca-cli、orca-computer-use 和 orchestration |
| 4 | 撤回最近一次由本工具管理的技能版本，保留同名的手动安装和本地快照 |
| 5 | 登录 GitHub，绑定个人私有库，立即接收并开启定时检查 |
| 6 | 关闭定时检查，保留技能和绑定记录 |
| 7 | 重写当前编辑目录的 `skills.sha256`，不提交、不上传 |

## 本机文件与故障排查

- 每个版本只保存一份，位于 `~/.ai-workspace-kit/<版本号>/skills/`。链接放在 `~/.agents/skills`、`~/.claude/skills` 和 `~/.codex/skills`。遇到同名文件、目录或外部链接时保留它们。不同工具可见的技能受各自加载规则影响。
- 发现本地内容被手动修改、清单不符或远端历史分叉时，先保留改动，再排查。不要直接编辑 `~/.ai-workspace-kit/github/` 或版本快照。查看后台记录可用 `tail -n 30 ~/.ai-workspace-kit/receive.log`。
- 想长期停留在旧版，先选 **6** 再选 **4**。不关闭自动接收时，下一次新提交可能重新应用新版。回退不会卸载通过 Homebrew 或 Orca 单独安装的软件。
- 定时任务是当前用户的 `local.ai-workspace-kit.receive`。安装器和接收程序只在手动开启时复制到本机，后台不会直接执行从远端下载的新安装器。要升级接收程序，请先审阅新版再从新版菜单选 **5**。
- 如需解除旧绑定，先关闭定时任务，逐版撤回直至没有受管链接，再备份并移走 `~/.ai-workspace-kit/`。仍在使用时不要删除这个目录。

## 开发检查

`python3 -I -B tests/test_sync.py` 只在临时目录用本地 Git 仓库验证安装、更新、冲突保护和回退。GitHub 身份检查使用模拟数据，不需要令牌，不启动真实定时任务。
