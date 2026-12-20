"""用本地 Git 仓库验证接收、冲突保护和回退，不启动后台服务。"""
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


class SyncTest(unittest.TestCase):
    def test_sync(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            home, repo = root / "模拟用户 Home", root / "local upstream"
            home.mkdir()
            repo.mkdir()
            # 模块导入时就会确定安装目录，先隔离环境，避免继承外部 Git 仓库或凭据。
            env = dict(HOME=str(home), PATH=os.environ["PATH"], GIT_CONFIG_NOSYSTEM="1",
                       GIT_CONFIG_GLOBAL=os.devnull, GIT_ALLOW_PROTOCOL="file")
            tools = Path(__file__).resolve().parents[1] / "tools"
            with patch.dict(os.environ, env, clear=True), patch.object(sys, "path", [str(tools), *sys.path]):
                import receive
                import skills

                self.assertEqual(skills.HOME, home)
                self.assertIn(home, receive.REPO.resolve().parents)
                receive.STORE.mkdir()

                def git(*args):
                    subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                                    "-c", "core.hooksPath=/dev/null", *args], cwd=repo, check=True)

                git("init", "-q", "-b", "main", "--template=")
                source = repo / "skills/sample/SKILL.md"
                source.parent.mkdir(parents=True)

                def release(text):
                    source.write_text(text, encoding="utf-8")
                    checksum = hashlib.sha256(source.read_bytes()).hexdigest()
                    (repo / "skills.sha256").write_text(f"{checksum}  skills/sample/SKILL.md\n")
                    git("add", "--", "skills", "skills.sha256")
                    git("commit", "-qm", text)

                own = home / ".claude/skills/sample/SKILL.md"
                own.parent.mkdir(parents=True)
                own.write_text("original")
                installed = home / ".agents/skills/sample/SKILL.md"
                url = str(repo)
                release("v1")
                receive.fetch(url, initial=True)
                self.assertEqual(installed.read_text(), "v1")
                receive.fetch(url)
                release("v2")
                receive.fetch(url)
                self.assertEqual(installed.read_text(), "v2")

                # 用户主动撤回后，下一轮接收同一提交时应保留撤回结果。
                skills.manage("undo")
                receive.fetch(url)
                self.assertEqual(installed.read_text(), "v1")

                (source.parent / "outside").symlink_to(own)
                release("v3")
                with self.assertRaises(ValueError):
                    receive.fetch(url)
                self.assertEqual(installed.read_text(), "v1")
                self.assertEqual(own.read_text(), "original")
                (source.parent / "outside").unlink()
                release("v4")
                receive.fetch(url)
                self.assertEqual(installed.read_text(), "v4")

                # 模拟两位不同的 GitHub 用户，确保切换账号或仓库转公开都不能继续接收。
                user = dict(login="example", id=1)
                private = dict(name="my-skills", full_name="example/my-skills", id=10,
                               owner=user, private=True, default_branch="main")
                with patch.object(receive, "github", side_effect=[user, private]), patch.object(receive, "fetch"):
                    receive.receive("my-skills")
                for changed in (dict(private, private=False), dict(private, id=11),
                                dict(private, owner=dict(id=2))):
                    with patch.object(receive, "github", side_effect=[user, changed]), self.assertRaises(ValueError):
                        receive.receive()


if __name__ == "__main__":
    unittest.main()
