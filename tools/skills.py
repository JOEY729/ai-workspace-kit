"""同一用户共享一份 Skill。只维护本工具创建的链接，不修改各应用的配置。"""
import fcntl
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

PACK = Path(__file__).resolve().parents[1]
HOME = Path.home().resolve()
STORE = HOME / ".ai-workspace-kit"
# Codex 和 Antigravity 都支持 .agents，另保留 Codex 桌面端的目录兼容入口。
ROOTS = (".agents/skills", ".codex/skills", ".claude/skills")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check_folder(folder):
    for part in (folder, *folder.parents):
        if part == HOME:
            return
        require(not part.is_symlink() and (not part.exists() or part.is_dir()),
                f"目录已重定向或被占用，保留原状：{part}")
    raise ValueError("目标应在当前用户目录内")


def inventory(folder, installed=False):
    require(folder.is_dir() and not folder.is_symlink(), f"缺少技能目录 {folder}")
    names = set()
    rows = []
    for entry in sorted(folder.rglob("*"), key=lambda p: p.as_posix()):
        rel = entry.relative_to(folder).as_posix()
        # 拒绝把包外的文件、隐藏配置或依赖缓存带进接收快照。
        require(not entry.is_symlink(), f"不支持符号链接 {rel}")
        if entry.name == ".DS_Store":
            continue
        if installed and ((entry.name == "__pycache__" and entry.is_dir()) or
                          (entry.parent.name == "__pycache__" and entry.suffix == ".pyc" and entry.is_file())):
            continue
        # 避免把常见的 Git 忽略项写进清单，导致另一台设备收到缺失文件的版本。
        name = entry.name.lower()
        require(not name.startswith(".") and name not in {"auth.json", "node_modules", "__pycache__"} and
                not any(s in name for s in ("credentials", "cookie", "secrets", ".sqlite")) and
                not name.endswith((".pem", ".p12", ".key", ".pyc", ".db", ".pfx", ".log", ".zip",
                                   ".crt", ".kdbx", ".mobileprovision", ".command~", ".swp")) and
                rel.isprintable(), f"请移出依赖、缓存或敏感文件 {rel}")
        if entry.is_dir():
            continue
        require(entry.is_file() and "/" in rel, f"请检查文件位置 {rel}")
        names.add(rel.split("/")[0])
        rows.append(f"{digest(entry.read_bytes())}  skills/{rel}\n")
    require(names and all(re.fullmatch(r"[a-z0-9][a-z0-9-]*", n) and
                          (folder / n / "SKILL.md").is_file() for n in names), "技能目录或名称不正确")
    return names, "".join(rows).encode()


def verify(folder, manifest, installed=False):
    names, actual = inventory(folder, installed)
    require(manifest == actual, f"技能内容与清单不符，已保留原文件。请核对 {folder}")
    return names


def version_names(version):
    if not version:
        return set()
    folder = STORE / version
    check_folder(folder / "skills")
    manifest = (folder / "skills.sha256").read_bytes()
    require(digest(manifest) == version, "旧版本清单已改变，请先检查")
    return verify(folder / "skills", manifest, installed=True)


def run(action, pack=PACK):
    check_folder(STORE)
    history = STORE / "history.json"
    require(not history.is_symlink(), "版本记录不能是链接")
    versions = json.loads(history.read_text()) if history.exists() else []
    require(isinstance(versions, list) and all(isinstance(v, dict) and
            re.fullmatch("[a-f0-9]{64}", str(v.get("id"))) and isinstance(v.get("links"), list)
            for v in versions), "版本记录格式异常")
    old = versions[-1]["id"] if versions else ""
    owned = versions[-1]["links"] if versions else []
    before = version_names(old)
    if action == "undo":
        if not versions:
            print("没有需要撤回的版本。")
            return
        versions.pop()
        new = versions[-1]["id"] if versions else ""
        restore = versions[-1]["links"] if versions else []
        after = version_names(new)
    else:
        index = pack / "skills.sha256"
        require(not index.is_symlink() and index.is_file(), "缺少普通文件 skills.sha256")
        manifest = index.read_bytes()
        new = digest(manifest)
        after = verify(pack / "skills", manifest)
        if new != old and ((STORE / new).exists() or (STORE / new).is_symlink()):
            version_names(new)

    # 只允许替换上次安装时指向本地版本目录的链接。普通文件、同名目录、断链均保留。
    changes = []
    managed = []
    for relative in ROOTS:
        root = HOME / relative
        check_folder(root)
        conflicts = []
        start = len(changes)
        for name in sorted(before | after):
            dst = root / name
            key = relative + "/" + name
            previous = STORE / old / "skills" / name if name in before and key in owned else None
            wanted = name in after and (action != "undo" or key in restore)
            target = STORE / new / "skills" / name if wanted else None
            if dst.is_symlink() or dst.exists():
                if not (previous and dst.is_symlink() and os.readlink(dst) == str(previous)):
                    if target:
                        conflicts.append(name)
                    continue
            else:
                previous = None
            if target:
                managed.append(key)
            if previous != target:
                changes.append((dst, previous, target))
        print(f"~/{relative}  变更 {len(changes) - start} 项，保留 {len(conflicts)} 个同名入口")
        if conflicts:
            print("  " + "、".join(conflicts))
    print(f"目标版本 {new[:10] or '未安装'}，共 {len(after)} 个 Skill")
    if action == "plan":
        return
    if not changes and new == old:
        print("已是当前版本，无需变更。")
        return
    if action == "install" and not changes and not before:
        print("没有空闲入口，已保留原有安装。")
        return

    # 记录每台电脑真正装过的入口，回退时不补建当初因同名被跳过的项目。
    if action == "install":
        if new != old:
            versions.append({"id": new, "links": managed})
        else:
            versions[-1]["links"] = managed
        release = STORE / new
        if not release.exists():
            with tempfile.TemporaryDirectory(dir=STORE) as tmp:
                stage = Path(tmp) / "release"
                shutil.copytree(pack / "skills", stage / "skills", symlinks=True)
                (stage / "skills.sha256").write_bytes(manifest)
                verify(stage / "skills", manifest)
                stage.rename(release)

    # 先准备完整版本，再逐个切换入口。写入失败时按相反顺序恢复已切换的入口。
    with tempfile.TemporaryDirectory(dir=STORE) as tmp:
        state = Path(tmp) / "history"
        state.write_text(json.dumps(versions, indent=2))
        done = []
        try:
            for dst, previous, target in changes:
                dst.parent.mkdir(parents=True, exist_ok=True)
                if previous:
                    require(dst.is_symlink() and os.readlink(dst) == str(previous), f"入口已改变 {dst}")
                    dst.unlink()
                done.append((dst, previous, target))
                if target:
                    dst.symlink_to(target)
            state.replace(history)
        except BaseException:
            for dst, previous, target in reversed(done):
                if dst.is_symlink() and os.readlink(dst) == str(target):
                    dst.unlink()
                if previous and not (dst.is_symlink() or dst.exists()):
                    dst.symlink_to(previous)
            raise
    print("入口已更新。已有文件和历史副本保留。请重新打开相关工具的新会话。")


def manage(action, pack=PACK):
    if action == "index":
        names, manifest = inventory(pack / "skills")
        with tempfile.NamedTemporaryFile(dir=pack, delete=False) as tmp:
            tmp.write(manifest)
        os.replace(tmp.name, pack / "skills.sha256")
        print(f"已刷新 {len(names)} 个技能的清单。请核对文件内容后再提交。")
        return
    # 定时接收与手动安装共用一把锁，防止同时改写入口和回退记录。
    require(action in ("plan", "install", "undo"), "只支持 plan、install、undo 或 index")
    if action == "plan":
        return run(action, pack)
    check_folder(STORE)
    STORE.mkdir(exist_ok=True)
    handle = os.open(STORE, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run(action, pack)
    finally:
        os.close(handle)


if __name__ == "__main__":
    os.umask(0o077)
    try:
        manage(sys.argv[1] if len(sys.argv) == 2 else "plan")
    except (OSError, ValueError) as error:
        sys.exit(f"操作未完成。{error}")
