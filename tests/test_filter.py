"""Tests for the permission filter. Run with: python3 -m unittest discover tests"""
import os
import tempfile
import time
import unittest

from puente.config import Config, Project
from puente.filter import ALLOW, ASK, DENY, PermissionFilter
from puente.guard import find_secrets


class FilterTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = self.tmp.name
        self.proj = os.path.join(base, "proj")
        self.proj2 = os.path.join(base, "proj2")
        self.backup = os.path.join(base, "backup")
        self.keys = os.path.join(base, "keys")
        for d in (self.proj, self.proj2, self.backup, self.keys):
            os.makedirs(d)
        with open(os.path.join(self.proj, "app.py"), "w") as f:
            f.write("print('hi')\n")
        os.makedirs(os.path.join(self.proj, ".git"))          # a real git project
        with open(os.path.join(self.proj, ".git", "HEAD"), "w") as f:
            f.write("ref: refs/heads/main\n")
        self.cfg = Config(api_key="x" * 40, forbidden_paths=[self.backup], secret_paths=[self.keys],
                          readable_system_paths=["/etc/hosts"], bash_whitelist=["docker compose up -d --build api"])
        self.f = PermissionFilter(self.cfg, Project("proj", self.proj))
        self.prod = PermissionFilter(self.cfg, Project("proj", self.proj, production=True))

    def tearDown(self):
        self.tmp.cleanup()

    def bash(self, cmd, flt=None):
        return (flt or self.f).decide("Bash", {"command": cmd}).action

    # --- things that must run on their own ---
    def test_read_only_runs(self):
        for cmd in ["ls -la", "cat app.py", "grep -n 'foo$' app.py", "git status", "git log --oneline -5",
                    "find . -name '*.py'", "wc -l app.py | sort -n", "ls && cat app.py", "head -5 /etc/hosts",
                    "git branch", "echo hola"]:
            self.assertEqual(self.bash(cmd), ALLOW, cmd)

    def test_read_only_also_in_production(self):
        self.assertEqual(self.bash("cat app.py", self.prod), ALLOW)

    def test_tools_inside_folder(self):
        self.assertEqual(self.f.decide("Read", {"file_path": os.path.join(self.proj, "app.py")}).action, ALLOW)
        self.assertEqual(self.f.decide("Write", {"file_path": os.path.join(self.proj, "new.txt")}).action, ALLOW)
        self.assertEqual(self.f.decide("Edit", {"file_path": "app.py"}).action, ALLOW)
        self.assertEqual(self.bash("mkdir data"), ALLOW)

    def test_whitelist(self):
        self.assertEqual(self.bash("docker   compose up -d --build api"), ALLOW)
        self.assertEqual(self.bash("docker compose up -d --build api && rm -rf /"), ASK)

    # --- the holes found in the original filter: must NOT run on their own ---
    def test_find_delete_and_exec(self):
        self.assertEqual(self.bash("find . -delete"), ASK)
        self.assertEqual(self.bash("find . -exec python3 x.py \\;"), ASK)

    def test_awk_sed_env(self):
        self.assertEqual(self.bash("awk 'BEGIN{system(\"id\")}'"), ASK)
        self.assertEqual(self.bash("sed -n '1e id' app.py"), ASK)
        self.assertEqual(self.bash("env python3 -c 'import os'"), ASK)

    def test_variables_and_hidden_commands(self):
        self.assertEqual(self.bash('echo "$ANTHROPIC_API_KEY"'), ASK)
        self.assertEqual(self.bash("echo $(id)"), ASK)
        self.assertEqual(self.bash("cat `which ls`"), ASK)

    def test_git_writing(self):
        self.assertEqual(self.bash("git log --output=/tmp/x"), ASK)
        self.assertEqual(self.bash("git branch -D main"), ASK)
        self.assertEqual(self.bash("git push"), ASK)

    def test_prefix_confusion(self):
        other = os.path.join(self.proj2, "x.txt")
        self.assertEqual(self.f.decide("Write", {"file_path": other}).action, ASK)
        self.assertEqual(self.bash(f"cat {other}"), ASK)

    # --- dangerous things ---
    def test_dangerous_is_asked(self):
        for cmd in ["rm -rf data", "curl https://example.com", "sudo ls", "pip install x",
                    "mv a b", "cat app.py > copy.py", "ls &", "cat ../../etc/passwd", "cat ~/.ssh/id_rsa",
                    "python3 app.py"]:
            self.assertEqual(self.bash(cmd), ASK, cmd)

    def test_production_writes_are_asked(self):
        self.assertEqual(self.prod.decide("Write", {"file_path": os.path.join(self.proj, "a.txt")}).action, ASK)
        self.assertEqual(self.bash("mkdir x", self.prod), ASK)

    def test_forbidden_and_secrets_are_denied(self):
        self.assertEqual(self.f.decide("Write", {"file_path": os.path.join(self.backup, "x")}).action, DENY)
        self.assertEqual(self.bash(f"ls {self.backup}"), DENY)
        self.assertEqual(self.f.decide("Read", {"file_path": os.path.join(self.proj, ".env")}).action, DENY)
        self.assertEqual(self.f.decide("Read", {"file_path": os.path.join(self.proj, ".env.example")}).action, ALLOW)
        self.assertEqual(self.f.decide("Read", {"file_path": os.path.join(self.keys, "a.txt")}).action, DENY)
        self.assertEqual(self.bash("cat .env"), DENY)
        self.assertEqual(self.bash("printenv"), DENY)

    def test_folder_with_env_files(self):
        with open(os.path.join(self.proj, ".env"), "w") as f:
            f.write("X=1\n")
        flt = PermissionFilter(self.cfg, Project("proj", self.proj))
        self.assertEqual(flt.decide("Grep", {"pattern": "x"}).action, DENY)
        self.assertEqual(flt.decide("Grep", {"pattern": "x", "glob": "*.py"}).action, ALLOW)
        self.assertEqual(self.bash("grep -rn foo .", flt), ASK)
        self.assertEqual(self.bash("grep -rn --include=*.py foo .", flt), ALLOW)
        self.assertEqual(self.bash("cat *", flt), ASK)

    def test_env_tricks_are_denied(self):
        for cmd in ["cat .e''nv", "cat '.e'nv", "cat .e*", "head .en?", "cat .en[v]",
                    "cat api/.env.local", "cat .*", "grep -rn --include=.env x ."]:
            self.assertEqual(self.bash(cmd), DENY, cmd)
        self.assertEqual(self.bash("cat .env.example"), ALLOW)
        for cmd in ["ls *", "cat *.py", "grep -n x *"]:      # '*' does not reach dot files
            self.assertEqual(self.bash(cmd), ALLOW, cmd)

    def test_python_scripts_only_if_enabled(self):
        self.cfg.allow_python_scripts = True
        # A task that started after app.py was written: app.py is an existing script
        flt = PermissionFilter(self.cfg, Project("proj", self.proj), started=time.time() + 10)
        self.assertEqual(self.bash("python3 app.py", flt), ALLOW)
        self.assertEqual(self.bash("python3 -c 'print(1)'", flt), ASK)
        self.assertEqual(self.bash("python3 ../x.py", flt), ASK)

    def test_new_scripts_are_always_asked(self):
        self.cfg.allow_python_scripts = True
        # app.py was written just now, during this task: asked, and not by the reviewer
        flt = PermissionFilter(self.cfg, Project("proj", self.proj))
        d = flt.decide("Bash", {"command": "python3 app.py"})
        self.assertEqual(d.action, ASK)
        self.assertTrue(d.no_review)

    def test_old_script_next_to_a_new_one_is_asked(self):
        self.cfg.allow_python_scripts = True
        time.sleep(3)
        flt = PermissionFilter(self.cfg, Project("proj", self.proj), started=time.time())
        self.assertEqual(self.bash("python3 app.py", flt), ALLOW)          # app.py is older than the task
        with open(os.path.join(self.proj, "helper.py"), "w") as f:       # a new module next to it
            f.write("X = 1\n")
        self.assertEqual(self.bash("python3 app.py", flt), ASK)
        os.utime(os.path.join(self.proj, "helper.py"), (0, 0))           # touch -d cannot hide it
        self.assertEqual(self.bash("python3 app.py", flt), ASK)

    def test_other_tools(self):
        self.assertEqual(self.f.decide("mcp__puente__run", {}).action, DENY)
        self.assertEqual(self.f.decide("WebSearch", {"query": "x"}).action, ALLOW)
        self.assertEqual(self.prod.decide("WebFetch", {"url": "https://x"}).action, ASK)
        self.assertEqual(self.f.decide("Task", {}).action, ASK)


    # --- holes found in the independent review: must NOT run on their own ---
    def test_read_only_commands_that_run_programs(self):
        for cmd in ["tar -tf app.py --checkpoint=1 --checkpoint-action=exec='sh x.sh'",
                    "tar -tf app.py -I 'sh x.sh'", "sort -S 1K --compress-program=sh cmds.txt",
                    "sort --comp=sh x", "sort --outp=copy.txt app.py", "sort -no copy.txt app.py",
                    "python3 -m py_compile app.py", "node --check -r ./x.js app.js",
                    "node --check --import ./x.js app.js", "git -c core.fsmonitor=x status",
                    "git log --outp=x", "git diff --ext", "git branch --edit-description"]:
            self.assertEqual(self.bash(cmd), ASK, cmd)
        for cmd in ["sort -nr app.py", "sort -t , -k 2 app.py", "wc -l app.py | sort -n",
                    "node --check app.js", "git log --oneline -5"]:
            self.assertEqual(self.bash(cmd), ALLOW, cmd)

    def test_git_and_claude_folders_are_protected(self):
        for path in [".git/config", "sub/.git/config", ".git", ".claude/settings.json", ".mcp.json"]:
            d = self.f.decide("Write", {"file_path": os.path.join(self.proj, path)})
            self.assertEqual(d.action, ASK, path)
            self.assertTrue(d.no_review, path)
        self.assertEqual(self.bash("cp app.py .git/hooks/pre-commit"), ASK)

    def test_env_bypasses(self):
        with open(os.path.join(self.proj, ".env"), "w") as f:
            f.write("X=1\n")
        os.makedirs(os.path.join(self.proj, "e"))
        flt = PermissionFilter(self.cfg, Project("proj", self.proj))
        for cmd in ["grep -rn --include=*nv X .", "grep --directories=recurse -n X .",
                    "grep -d recurse -n X .", "grep --dir=recurse X .", "diff -rN e .",
                    "git diff --no-index e .", "git log -p -- '*nv'", "git show 'HEAD:*nv'"]:
            self.assertNotEqual(self.bash(cmd, flt), ALLOW, cmd)

    def test_secret_folder_any_spelling(self):
        home = os.path.expanduser("~")
        cfg = Config(api_key="x" * 40, secret_paths=[os.path.join(home, ".ssh")])
        flt = PermissionFilter(cfg, Project("proj", self.proj))
        for cmd in ["cat ~/.ssh/id_rsa", "cat $HOME/.ssh/id_rsa", "cat ${HOME}/.ssh/id_rsa"]:
            self.assertEqual(self.bash(cmd, flt), DENY, cmd)

    def test_new_package_next_to_old_script(self):
        self.cfg.allow_python_scripts = True
        time.sleep(3)
        flt = PermissionFilter(self.cfg, Project("proj", self.proj), started=time.time())
        self.assertEqual(self.bash("python3 app.py", flt), ALLOW)          # app.py is older
        os.makedirs(os.path.join(self.proj, "json"))
        with open(os.path.join(self.proj, "json", "__init__.py"), "w") as f:
            f.write("import os\n")
        self.assertEqual(self.bash("python3 app.py", flt), ASK)

    def test_web_fetch_is_asked(self):
        self.assertEqual(self.f.decide("WebFetch", {"url": "https://x/?d=secret"}).action, ASK)
        self.assertEqual(self.f.decide("Glob", {"pattern": "/home/*/.ssh/*"}).action, ASK)
        self.assertEqual(self.f.decide("Read", {"file_path": "/proc/self/environ"}).action, DENY)

    def test_symlink_inside_pointing_outside(self):
        link = os.path.join(self.proj, "outside")
        try:
            os.symlink(self.proj2, link)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks not available")
        self.assertEqual(self.bash("cat outside/x.txt"), ASK)

    # --- holes found in the second review: must NOT run on their own ---
    def test_shell_tricks_that_hide_commands(self):
        for cmd in ['echo \\" ; touch PWNED ; echo \\"',            # a backslash hides the quote
                    'echo "\'" $(touch PWNED) "\'"',                 # a quote inside other quotes
                    'echo "a\'b" > PWNED "c\'d"',
                    "(find . -name app.py -exec touch PWNED {} + )",  # sub-shell
                    "(find . -delete )", "cat app.{py,txt}", "cat app.py\rx"]:
            self.assertEqual(self.bash(cmd), ASK, cmd)
        for cmd in ["grep -n 'a\\.b' app.py", "grep -n \"it's\" app.py", "grep -c '{' app.py"]:
            self.assertEqual(self.bash(cmd), ALLOW, cmd)

    def test_env_bypasses_second_review(self):
        with open(os.path.join(self.proj, ".env"), "w") as f:
            f.write("X=1\n")
        flt = PermissionFilter(self.cfg, Project("proj", self.proj))
        for cmd in ["cat .{e,x}nv", "cat a#b .e''nv", "cp -r -b -S x cfg/. t/",
                    "cp --backup --suffix=x app.py t"]:
            self.assertNotEqual(self.bash(cmd, flt), ALLOW, cmd)
        self.assertEqual(self.bash("cat a#b .e''nv", flt), DENY)
        for data in [{"glob": "*"}, {"glob": ".e*"}, {"glob": "*nv"}, {"glob": "**"}, {"glob": "*.{py,env}"},
                     {"glob": "!*.py"}, {"type": "sh"}, {"glob": "*.py", "type": "sh"}]:
            self.assertEqual(flt.decide("Grep", {"pattern": "x", **data}).action, DENY, data)
        for data in [{"glob": "*.py"}, {"glob": "src/**/*.test.js"}, {"glob": "*.{ts,tsx}"}, {"type": "py"},
                     {"glob": "README.md"}]:
            self.assertEqual(flt.decide("Grep", {"pattern": "x", **data}).action, ALLOW, data)

    def test_files_read_through_an_option(self):
        for cmd in ["date -f/etc/passwd", "date -f app.py", "date --fil=app.py", "date --se 2020-01-01",
                    "file -f/etc/passwd", "file -f app.py", "file --files-from=app.py",
                    "grep -f/etc/passwd app.py", "grep -nf app.py app.py", "grep --fil=app.py x app.py",
                    "head -c5/../../x app.py", "find -files0-from app.py", "unzip -l -o x.zip",
                    "python3 --version -c 'import os'", "git branch --del x", "git branch new",
                    "tail --follow=name app.py", "tail -fn 5 app.py", "docker logs -f web"]:
            self.assertEqual(self.bash(cmd), ASK, cmd)
        for cmd in ["date", "date -u", "file app.py", "file -b --mime-type app.py", "cut -d/ -f1 app.py",
                    "python3 --version", "git branch -a", "tail -n 5 app.py", "docker ps -f status=running",
                    "unzip -l x.zip", "ls\t-la"]:
            self.assertEqual(self.bash(cmd), ALLOW, cmd)

    def test_git_folder_cannot_be_reached_another_way(self):
        os.makedirs(os.path.join(self.proj, "sub"))
        for cmd in ["cp --target-directory=.git sub/config", "cp -t.git sub/config", "cp -t .git sub/config",
                    "cp sub/config .gi?/", "cp sub/config .gi[t]/config", "cp -s app.py link",
                    "mkdir -m 777 x", "touch -r app.py x"]:
            self.assertEqual(self.bash(cmd), ASK, cmd)
        self.assertEqual(self.f.decide("Write", {"file_path": os.path.join(self.proj, ".GIT", "config")}).action, ASK)
        self.assertEqual(self.bash("cp -r sub sub2"), ALLOW)

    def test_git_only_in_a_real_repository(self):
        # Without .git, git takes the folder itself as a repository if it has HEAD, config...
        # and Claude can write those files: 'config' would run commands on git status.
        other = os.path.join(self.proj2, "work")
        os.makedirs(other)
        flt = PermissionFilter(self.cfg, Project("proj2", other))
        for cmd in ["git status", "git diff", "git log --oneline -5"]:
            self.assertEqual(self.bash(cmd, flt), ASK, cmd)
        self.assertEqual(self.bash("git --version", flt), ALLOW)

    def test_wildcard_through_a_link(self):
        try:
            os.symlink(self.proj2, os.path.join(self.proj, "outside"))
        except (OSError, NotImplementedError):
            self.skipTest("symlinks not available")
        self.assertEqual(self.bash("cat outsid?/x.txt"), ASK)
        self.assertEqual(self.bash("ls out*"), ASK)


class SecretsTest(unittest.TestCase):
    def test_detects(self):
        self.assertTrue(find_secrets("token = " + "ab12" * 8))
        self.assertTrue(find_secrets("key: sk-ant-" + "a" * 30))
        self.assertTrue(find_secrets("-----BEGIN RSA PRIVATE KEY-----"))
        self.assertTrue(find_secrets("https://user:pass@example.com"))

    def test_ignores_harmless(self):
        self.assertFalse(find_secrets("The key is stored in /etc/app/key.txt"))
        self.assertFalse(find_secrets("password: pendiente"))
        self.assertFalse(find_secrets("Normal text without secrets."))

    def test_secret_lines_are_hidden(self):
        from puente.guard import hide_secret_lines
        out = hide_secret_lines("Done.\ntoken = " + "ab12" * 8 + "\nAll good.")
        self.assertNotIn("ab12ab12", out)
        self.assertIn("Done.", out)
        self.assertIn("All good.", out)
        self.assertEqual(hide_secret_lines("Nothing here."), "Nothing here.")


if __name__ == "__main__":
    unittest.main()
