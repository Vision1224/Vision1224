import os, re, subprocess, tempfile, unittest
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SCRIPT = os.path.join(ROOT, "scripts", "push_refresh_branch.sh")
def rd(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f: return f.read()
def sh(args, cwd, check=True):
    return subprocess.run(args, cwd=cwd, check=check, capture_output=True, text=True)

class StaticChecks(unittest.TestCase):
    def test_no_force_push_anywhere(self):
        for f in (".github/workflows/update-profile.yml", "scripts/push_refresh_branch.sh"):
            code = "\n".join(l for l in rd(f).splitlines() if not l.lstrip().startswith("#"))
            self.assertNotRegex(code, r"--force|force-with-lease|push\s+(-\w*f|\S*\s+\+)|\+refs")
    def test_workflow_manual_only_and_pr_only(self):
        w = rd(".github/workflows/update-profile.yml")
        self.assertIn("workflow_dispatch", w)
        self.assertNotRegex(w, r"(?m)^\s{0,2}schedule:")
        self.assertIn("push_refresh_branch.sh", w)
    def test_pycache_untracked_and_ignored(self):
        tracked = sh(["git", "ls-files"], ROOT).stdout
        self.assertNotIn("__pycache__", tracked); self.assertNotIn(".pyc", tracked)
        gi = rd(".gitignore"); self.assertIn("__pycache__/", gi); self.assertIn("*.pyc", gi)
    def test_banner_and_verified_only_content_preserved(self):
        r = rd("README.md")
        self.assertIn('src="banner.svg"', r)
        self.assertTrue(os.path.exists(os.path.join(ROOT, "banner.svg")))
        self.assertIn("<!-- PROJECTS:START -->", r); self.assertIn("<!-- PROJECTS:END -->", r)
        s = rd("scripts", "update_profile.py")
        self.assertIn('repo.get("fork")', s); self.assertIn('repo.get("archived")', s)

class PushScript(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.bare = os.path.join(self.d, "remote.git"); sh(["git", "init", "-q", "--bare", "-b", "main", self.bare], self.d)
        self.w = os.path.join(self.d, "w"); sh(["git", "clone", "-q", self.bare, self.w], self.d)
        for k, v in (("user.name", "t"), ("user.email", "t@example.invalid")): sh(["git", "config", k, v], self.w)
        open(os.path.join(self.w, "README.md"), "w").write("base\n")
        sh(["git", "add", "."], self.w); sh(["git", "commit", "-qm", "base"], self.w)
        sh(["git", "push", "-q", "origin", "HEAD:main"], self.w)
    def run_script(self, check=True): return sh(["bash", SCRIPT, "auto/x"], self.w, check)
    def edit(self, txt): open(os.path.join(self.w, "README.md"), "w").write(txt)
    def head(self, ref): return sh(["git", "--git-dir", self.bare, "rev-parse", ref], self.d).stdout.strip()
    def test_no_change_no_push(self):
        self.run_script(); self.assertNotIn("refs/heads/auto/x", sh(["git", "--git-dir", self.bare, "for-each-ref"], self.d).stdout)
    def test_creates_then_fast_forwards_keeping_history(self):
        self.edit("v1\n"); self.run_script(); first = self.head("auto/x")
        sh(["git", "checkout", "-q", "-f", "main"], self.w); self.edit("v2\n"); self.run_script()
        second = self.head("auto/x"); self.assertNotEqual(first, second)
        sh(["git", "--git-dir", self.bare, "merge-base", "--is-ancestor", first, second], self.d)
    def test_foreign_commit_on_remote_branch_is_preserved(self):
        self.edit("v1\n"); self.run_script()
        o = os.path.join(self.d, "o"); sh(["git", "clone", "-q", "-b", "auto/x", self.bare, o], self.d)
        for k, v in (("user.name", "h"), ("user.email", "h@example.invalid")): sh(["git", "config", k, v], o)
        open(os.path.join(o, "notes.txt"), "w").write("human\n"); sh(["git", "add", "."], o); sh(["git", "commit", "-qm", "human"], o)
        sh(["git", "push", "-q", "origin", "auto/x"], o); human = self.head("auto/x")
        sh(["git", "checkout", "-q", "-f", "main"], self.w); self.edit("v2\n"); self.run_script()
        sh(["git", "--git-dir", self.bare, "merge-base", "--is-ancestor", human, self.head("auto/x")], self.d)
    def test_race_fails_closed_without_overwrite(self):
        self.edit("v1\n"); self.run_script()
        # Simulate a concurrent writer winning between fetch and push via a pre-push-visible remote hook.
        hook = os.path.join(self.bare, "hooks", "pre-receive")
        open(hook, "w").write("#!/bin/sh\necho rejected >&2\nexit 1\n"); os.chmod(hook, 0o755)
        before = self.head("auto/x"); sh(["git", "checkout", "-q", "-f", "main"], self.w); self.edit("v2\n")
        r = self.run_script(check=False); self.assertNotEqual(r.returncode, 0); self.assertEqual(before, self.head("auto/x"))

if __name__ == "__main__": unittest.main()
