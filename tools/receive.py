"""按当前 macOS 用户接收本人私有库的发布版本，不上传机器上的任何文件。"""
import fcntl
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.request import getproxies, proxy_bypass

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from skills import HOME, STORE, check_folder, manage, require

LABEL = "local.ai-workspace-kit.receive"
PLIST = HOME / "Library/LaunchAgents" / (LABEL + ".plist")
DOMAIN = "gui/" + str(os.getuid())
SERVICE = STORE / "receiver"
REPO = STORE / "github"
BINDING = STORE / "binding.json"


def command(*args, cwd=None):
    return subprocess.run(args, cwd=cwd, check=True, text=True, stdout=subprocess.PIPE,
                          stdin=subprocess.DEVNULL, timeout=180).stdout.strip()


def github(path):
    return json.loads(command("gh", "api", "--hostname", "github.com", path))


def receive(repository=None):
    # launchd 不加载终端环境。仅为当前接收进程沿用这台 Mac 已启用的 HTTPS 代理。
    proxy = getproxies().get("https")
    if proxy and not proxy_bypass("github.com"):
        os.environ.setdefault("https_proxy", proxy)
    # 只在用户手动启用时允许首次绑定。身份只留在这台 Mac 上。
    require(not BINDING.is_symlink(), "绑定记录不能是符号链接")
    saved_binding = json.loads(BINDING.read_bytes()) if BINDING.exists() else None
    initial = repository is not None
    if not initial:
        require(saved_binding, "尚未绑定，请先从菜单启用自动接收")
        repository = saved_binding["repository"]
    require(isinstance(repository, str) and re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9._-]{0,99}", repository),
            "只填写仓库名，不含用户名或网址")
    user = github("user")
    name = user["login"] + "/" + repository
    repo = github("repos/" + name)
    require(repo["private"] and repo["owner"]["id"] == user["id"] and
            repo["full_name"].lower() == name.lower() and repo["default_branch"] == "main",
            "请选择本人名下、默认分支为 main 的私有库")
    binding = dict(owner_id=user["id"], repo_id=repo["id"], repository=repo["name"])
    require(saved_binding is None or saved_binding == binding, "账号或仓库已变，原绑定保持不变")
    name = repo["full_name"]
    # 多数轮次没有更新。先查提交号，避免每次唤起 Git 长连接，也保留用户手动回退的版本。
    saved = STORE / "received"
    if not initial and saved.is_file() and not saved.is_symlink() and (REPO / ".git").is_dir():
        tip = github("repos/" + name + "/git/ref/heads/main")["object"]["sha"]
        if saved.read_text().strip() == tip:
            return
    fetch("https://github.com/" + name + ".git", initial)
    if saved_binding is None:
        with BINDING.open("x") as out:
            json.dump(binding, out)


def fetch(url, initial=False):
    # 专用只读工作副本与写作目录分开，永远不执行下载来的安装器或 Git 钩子。
    check_folder(REPO / ".git")
    def git(*args):
        return command("git", "-c", "core.hooksPath=/dev/null", "-c", "http.version=HTTP/1.1",
                       "-c", "http.lowSpeedLimit=1", "-c", "http.lowSpeedTime=45", "-c", "credential.helper=",
                       "-c", "credential.https://github.com.helper=!gh auth git-credential",
                       *args, cwd=REPO)

    if not REPO.exists():
        command("git", "init", "-q", "--template=", str(REPO))
        git("config", "--local", "aiworkspace.source", url)
    require((REPO / ".git").is_dir() and git("config", "--local", "--get", "aiworkspace.source") == url,
            "同步目录不是本程序为这个仓库创建的，已保留原状")
    require(not git("status", "--porcelain", "--untracked-files=normal"), "同步副本有改动，已保留")
    git("fetch", "--quiet", "--no-tags", "--no-recurse-submodules", url, "refs/heads/main")
    target = git("rev-parse", "--verify", "FETCH_HEAD^{commit}")
    saved = STORE / "received"
    require(not saved.is_symlink(), "同步记录不能是链接")
    last = None
    if saved.exists():
        last = saved.read_text().strip()
        require(re.fullmatch("[0-9a-f]{40}", last), "同步记录格式异常")
        require(git("rev-parse", "HEAD") in (last, target), "同步目录的本地版本发生变化，已保留")
        if last == target and not initial:
            return
        # 只接受基于上次版本的新提交。回退、分叉时保留现有状态。
        git("merge-base", "--is-ancestor", last, target)
    git("checkout", "--quiet", "--detach", "--no-overwrite-ignore", target)
    try:
        manage("install", REPO)
    except Exception:
        # 校验失败时退回已接收的快照，让下一次修复提交可以继续接收。
        if last and not git("status", "--porcelain"):
            git("checkout", "--quiet", "--detach", "--no-overwrite-ignore", last)
        raise
    with tempfile.NamedTemporaryFile(dir=STORE, mode="w", delete=False) as tmp:
        tmp.write(target)
    os.replace(tmp.name, saved)
    print("收到 main 版本", target[:10])


def stop():
    check_folder(PLIST.parent)
    require(not PLIST.is_symlink(), "启动配置不能是符号链接")
    if PLIST.exists():
        job = plistlib.loads(PLIST.read_bytes())
        require(job["Label"] == LABEL and str(SERVICE / "receive.py") in job["ProgramArguments"],
                "同名启动配置已有其他用途")
    if subprocess.run(["launchctl", "print", DOMAIN + "/" + LABEL],
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
        require(PLIST.is_file(), "已有同名服务，已停止操作")
        command("launchctl", "bootout", DOMAIN + "/" + LABEL)
    PLIST.unlink(missing_ok=True)


def enable(repository):
    check_folder(SERVICE)
    receive(repository)
    stop()
    SERVICE.mkdir(exist_ok=True)
    # 只在用户手动启用时更新定时程序，后续更新只接收资料与技能。
    for name in ("skills.py", "receive.py"):
        path = SERVICE / name
        require(not path.is_symlink(), "同步程序不能是链接")
        shutil.copyfile(HERE / name, path)
    path = "/usr/bin:/bin:/usr/sbin:/sbin:" + str(Path(shutil.which("gh")).parent)
    job = dict(Label=LABEL, ProgramArguments=[sys.executable, "-I", "-B", str(SERVICE / "receive.py"),
               "run"], StartInterval=900, ProcessType="Background",
               EnvironmentVariables={"PATH": path, "GIT_TERMINAL_PROMPT": "0", "GH_PROMPT_DISABLED": "1"},
               StandardOutPath=str(STORE / "receive.log"), StandardErrorPath=str(STORE / "receive.log"))
    PLIST.parent.mkdir(parents=True, exist_ok=True)
    with PLIST.open("xb") as out:
        plistlib.dump(job, out)
    command("launchctl", "bootstrap", DOMAIN, str(PLIST))
    print("已启用每 15 分钟接收一次。日志见 ~/.ai-workspace-kit/receive.log")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        action = sys.argv[1]
        require(action in ("on", "run", "off"), "请选择 on 或 off")
        check_folder(STORE)
        STORE.mkdir(exist_ok=True)
        lock = os.open(STORE / "receive.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if action == "off":
            stop()
            print("已关闭自动接收，保留已安装的技能和本地副本。")
        elif action == "on":
            require(len(sys.argv) == 3, "需要指定个人私有仓库名")
            enable(sys.argv[2])
        else:
            receive()
    except (OSError, ValueError, KeyError, IndexError, subprocess.SubprocessError) as error:
        sys.exit(f"接收未完成：{error}")
