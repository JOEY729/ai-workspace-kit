#!/bin/zsh -f
set -eu
umask 077
cd "${0:A:h}"
export PATH="$HOME/.local/bin:$PATH:/opt/homebrew/bin:/usr/local/bin"
[ "$EUID" != 0 ] || { print '请用现在的普通登录账户打开，不要用 sudo。'; exit 1; }

# Finder 启动时不保证加载终端配置。优先识别现有安装，避免与 nvm、独立安装器争用命令名。
typeset -a missing
for pair in 'Orca:stablyai/orca/orca' 'Antigravity:antigravity' 'Antigravity IDE:antigravity-ide' 'ChatGPT:chatgpt'; do
  app=${pair%%:*}
  if [[ ! -d "/Applications/$app.app" && ! -d "$HOME/Applications/$app.app" ]]; then
    missing+=("${pair#*:}")
  fi
done
for pair in codex:codex claude:claude-code agy:antigravity-cli; do
  cli=${pair%%:*}
  installed=("$HOME"/.nvm/versions/node/*/bin/"$cli"(N))
  if ! command -v "$cli" >/dev/null && (( ! ${#installed} )); then
    missing+=("${pair#*:}")
  fi
done

run_tool() {
  if ! command -v python3 >/dev/null || { [[ "$(command -v python3)" == /usr/bin/python3 ]] && ! xcode-select -p >/dev/null 2>&1; }; then
    print '需要 Python 3。可从 python.org 安装，或先装 Apple 命令行工具，再重新打开。'
    return 1
  fi
  local tool="$1"
  shift
  python3 -I -B "tools/$tool.py" "$@"
}

print 'AI Workspace Kit   ·   macOS'
print '1   预览或更新通用 Skill（不联网）'
print '2   安装缺少的软件（需要 Homebrew 和网络）'
print '3   安装 Orca 自带的三个 Skill（需要已安装 Orca）'
print '4   撤回上次通用 Skill 安装或更新'
print '5   登录 GitHub 并开启自动接收（每 15 分钟）'
print '6   关闭自动接收，保留已装内容'
print '7   刷新当前目录的 Skill 清单（不上传）'
print '0   退出'
if (( ${#missing} )); then
  print -r -- "未检测到的软件  ${(j:、:)missing}"
else
  print '七项应用和命令均已找到，尚未检查登录状态。'
fi
read -r 'choice?请选择 [0–7]，回车只预览 > '
case "$choice" in
  1|'')
    run_tool skills plan
    read -r 'yes?现在按预览安装？保留已有同名内容。输入 y 执行，回车退出 > '
    if [[ "$yes" == [Yy] ]]; then run_tool skills install; fi
    ;;
  2)
    if (( ! ${#missing} )); then print '没有需要补装的软件。'; exit 0; fi
    command -v brew >/dev/null || { print '请先从 https://brew.sh/ 安装 Homebrew，再打开本菜单。'; exit 1; }
    read -r 'yes?逐个联网安装上面列出的缺项？输入 y 继续 > '
    if [[ "$yes" == [Yy] ]]; then
      failures=()
      for item in "${missing[@]}"; do
        brew install --cask "$item" || failures+=("$item")
      done
      if (( ${#failures} )); then print -r -- "未装成功  ${(j:、:)failures}"; exit 1; fi
      print '安装命令已完成。请打开应用，分别登录。'
    fi
    ;;
  3)
    orca_cli='/Applications/Orca.app/Contents/Resources/bin/orca'
    if [[ ! -x "$orca_cli" ]]; then orca_cli="$HOME/Applications/Orca.app/Contents/Resources/bin/orca"; fi
    [[ -x "$orca_cli" ]] || { print '未找到 Orca.app，请先安装。'; exit 1; }
    args=(skills install --skill orca-cli --skill orca-computer-use --skill orchestration)
    "$orca_cli" "${args[@]}" --dry-run
    read -r 'yes?按 Orca 的预览安装或更新自带技能？此项独立管理。输入 y 继续 > '
    if [[ "$yes" == [Yy] ]]; then "$orca_cli" "${args[@]}"; fi
    ;;
  4)
    read -r 'yes?只撤回本工具上次更改的 Skill 入口，保留本地副本。输入 y 继续 > '
    if [[ "$yes" == [Yy] ]]; then run_tool skills undo; fi
    ;;
  5)
    if ! command -v gh >/dev/null; then
      command -v brew >/dev/null || { print '请先从 https://cli.github.com/ 安装 GitHub CLI。'; exit 1; }
      read -r 'yes?需要 GitHub CLI，输入 y 用 Homebrew 安装 > '
      [[ "$yes" == [Yy] ]] || exit 0
      brew install gh
    fi
    gh auth status -h github.com >/dev/null 2>&1 || gh auth login -h github.com -p https --web
    owner=$(gh api --hostname github.com user --jq .login)
    print -r -- "当前账号 $owner。请先用 GitHub 模板创建本账号名下的私有库。"
    read -r 'repo?你的私有库名，回车使用 my-ai-skills > '
    repo=${repo:-my-ai-skills}
    print -r -- "将接收 $owner/$repo 的 main 分支，安装技能，今后每 15 分钟检查更新。"
    read -r 'yes?请确认你信任这个仓库中的所有技能和脚本。输入 y 启用 > '
    if [[ "$yes" == [Yy] ]]; then run_tool receive on "$repo"; fi
    ;;
  6)
    run_tool receive off
    ;;
  7)
    read -r 'yes?依据当前 skills/ 内容重新写入 skills.sha256？输入 y 继续 > '
    if [[ "$yes" == [Yy] ]]; then run_tool skills index; fi
    ;;
  0) exit 0 ;;
  *) print '未选择有效操作，已退出。' ;;
esac
