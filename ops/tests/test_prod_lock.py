"""
Prod write lock (ops/prod-lock.sh and the fab wrapper in fabfile.py).

Run from the repo root with the interpreter fab uses:
    /usr/bin/python3 -m unittest discover -s ops/tests -v

- acquire takes the lock and records holder, command, start time and a token; a second acquire is
  refused (exit 3) and shows who holds it;
- only the token's owner releases it; break --yes removes a stale lock;
- run holds the lock for the command, passes stdin and the exit code through, and releases on exit;
  run refuses (and does not run the command) while another session holds the lock;
- of many simultaneous acquires exactly one wins;
- fab's _prod_lock takes and releases the lock around a task body, refuses while it is held, and
  releases when the body fails;
- the nightly's Python lock (backend/ncaa/prod_lock.py) and the bash script are the same lock: each
  sees and respects the other's holder, a token works in either, and a deploy refuses while the
  nightly holds it;
- fab deploy --expect <sha> refuses (before any change) unless origin/main's HEAD is that commit.
"""
import contextlib
import importlib.util
import io
import os
import subprocess
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(ROOT, "ops", "prod-lock.sh")


class ScriptTests(unittest.TestCase):
    def setUp(self):
        self.lock = os.path.join(tempfile.mkdtemp(), "prod-lock")

    def sh(self, *args, stdin=None):
        return subprocess.run(["bash", SCRIPT, *args], capture_output=True, text=True, input=stdin,
                              env={**os.environ, "PROD_LOCK_DIR": self.lock})

    def test_acquire_records_holder_and_refuses_a_second_session(self):
        a = self.sh("acquire", "session-A", "fab", "deploy")
        self.assertEqual(a.returncode, 0)
        token = a.stdout.strip()
        status = self.sh("status").stdout
        self.assertIn("HELD", status)
        self.assertIn("holder=session-A", status)
        self.assertIn("command=fab deploy", status)
        self.assertIn("started=", status)
        self.assertIn(f"token={token}", status)

        b = self.sh("acquire", "session-B", "backfill")
        self.assertEqual(b.returncode, 3)
        self.assertIn("holder=session-A", b.stderr)
        self.assertIn("holder=session-A", self.sh("status").stdout)   # unchanged

    def test_only_the_owner_releases(self):
        token = self.sh("acquire", "A", "x").stdout.strip()
        wrong = self.sh("release", "not-the-token")
        self.assertEqual(wrong.returncode, 4)
        self.assertIn("HELD", self.sh("status").stdout)
        self.assertEqual(self.sh("release", token).returncode, 0)
        self.assertEqual(self.sh("status").stdout.strip(), "free")
        self.assertEqual(self.sh("release", token).returncode, 0)        # already free: no error

    def test_break_needs_yes(self):
        self.sh("acquire", "stale", "x")
        self.assertEqual(self.sh("break").returncode, 2)
        self.assertIn("HELD", self.sh("status").stdout)
        out = self.sh("break", "--yes")
        self.assertIn("holder=stale", out.stdout)
        self.assertEqual(self.sh("status").stdout.strip(), "free")

    def test_run_holds_the_lock_passes_stdin_and_exit_code_and_releases(self):
        inner = (f'PROD_LOCK_DIR={self.lock} bash {SCRIPT} status | head -1; '
                 'read line; echo "got:$line"; exit 7')
        r = self.sh("run", "session-A", "--", "bash", "-c", inner, stdin="hello\n")
        self.assertEqual(r.returncode, 7)
        self.assertIn("HELD", r.stdout)
        self.assertIn("got:hello", r.stdout)
        self.assertEqual(self.sh("status").stdout.strip(), "free")

    def test_run_refuses_while_held_and_does_not_run(self):
        self.sh("acquire", "session-A", "fab deploy")
        marker = os.path.join(os.path.dirname(self.lock), "ran")
        r = self.sh("run", "session-B", "--", "touch", marker)
        self.assertEqual(r.returncode, 3)
        self.assertFalse(os.path.exists(marker))
        self.assertIn("holder=session-A", self.sh("status").stdout)

    def test_simultaneous_acquires_one_winner(self):
        with ThreadPoolExecutor(max_workers=12) as pool:
            results = list(pool.map(lambda i: self.sh("acquire", f"s{i}", "x").returncode, range(12)))
        self.assertEqual(results.count(0), 1)
        self.assertEqual(results.count(3), 11)


def _load_fabfile():
    spec = importlib.util.spec_from_file_location("fabfile_under_test", os.path.join(ROOT, "fabfile.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class LocalConn:
    """Stands in for a fabric Connection: runs the command locally with bash."""

    def run(self, cmd, in_stream=None, hide=None, warn=False, **kw):
        r = subprocess.run(["bash", "-c", cmd], capture_output=True, text=True,
                           input=in_stream.read() if in_stream else None)
        return SimpleNamespace(exited=r.returncode, stdout=r.stdout, stderr=r.stderr)


@unittest.skipUnless(importlib.util.find_spec("fabric"), "fabric is not installed for this interpreter")
class FabWrapperTests(unittest.TestCase):
    def setUp(self):
        self.fab = _load_fabfile()
        self.fab.LOCK_DIR = os.path.join(tempfile.mkdtemp(), "prod-lock")
        os.environ["PROD_LOCK_HOLDER"] = "test-session"
        self.addCleanup(os.environ.pop, "PROD_LOCK_HOLDER", None)
        self.conn = LocalConn()

    def status(self):
        return self.fab._lock_run(self.conn, "status").stdout

    def test_takes_and_releases_around_the_task(self):
        with self.fab._prod_lock(self.conn, "fab deploy"):
            s = self.status()
            self.assertIn("holder=test-session", s)
            self.assertIn("command=fab deploy", s)
        self.assertEqual(self.status().strip(), "free")

    def test_refuses_while_another_session_holds_it(self):
        subprocess.run(["bash", SCRIPT, "acquire", "other-session", "backfill"], capture_output=True,
                       env={**os.environ, "PROD_LOCK_DIR": self.fab.LOCK_DIR})
        ran = []
        with self.assertRaises(SystemExit) as ctx:
            with self.fab._prod_lock(self.conn, "fab deploy"):
                ran.append(True)
        self.assertEqual(ran, [])
        self.assertIn("lock is held", str(ctx.exception))
        self.assertIn("holder=other-session", self.status())

    def test_releases_when_the_task_fails(self):
        with self.assertRaises(RuntimeError):
            with self.fab._prod_lock(self.conn, "fab migrate"):
                raise RuntimeError("migration failed")
        self.assertEqual(self.status().strip(), "free")


class _RecordingConn:
    """A fabric Connection stand-in that records commands; `fail` makes the matching command fail."""

    def __init__(self, fail=None, fail_warn=None, head="61ea4790000000000000000000000000000000aa"):
        self.cmds, self.fail, self.fail_warn, self.head = [], fail, fail_warn, head

    def run(self, cmd, warn=False, **kw):
        self.cmds.append(cmd)
        if self.fail and self.fail in cmd:
            raise RuntimeError(f"UnexpectedExit: {cmd}")        # what fabric raises without warn
        if self.fail_warn and self.fail_warn in cmd:
            return SimpleNamespace(exited=1, stdout="", stderr="permission denied")
        if cmd == "git rev-parse origin/main":
            return SimpleNamespace(exited=0, stdout=self.head + "\n", stderr="")
        if "curl" in cmd:
            return SimpleNamespace(exited=0, stdout="200\n", stderr="")
        return SimpleNamespace(exited=0, stdout="Total reclaimed space: 1GB\n", stderr="")

    def cd(self, path):
        return contextlib.nullcontext()


@unittest.skipUnless(importlib.util.find_spec("fabric"), "fabric is not installed for this interpreter")
class DeployPruneTests(unittest.TestCase):
    """fab deploy prunes old macfax images and week-old build cache after a successful deploy only."""

    def setUp(self):
        self.fab = _load_fabfile()
        self.fab._prod_lock = lambda conn, what: contextlib.nullcontext()
        self.fab._running_manage_commands = lambda conn: []

    def deploy(self, conn):
        self.fab._conn = lambda: contextlib.nullcontext(conn)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.fab.deploy.body(None)
        return out.getvalue()

    def test_prunes_after_up(self):
        conn = _RecordingConn()
        out = self.deploy(conn)
        prunes = [c for c in conn.cmds if "prune" in c]
        self.assertEqual(prunes, ["docker image prune -f --filter label=com.docker.compose.project=macfax",
                                  "docker builder prune -f --filter until=168h"])
        self.assertLess(max(i for i, c in enumerate(conn.cmds) if c.endswith("up -d")),
                        conn.cmds.index(prunes[0]))
        self.assertFalse(any("volume" in c or "system prune" in c for c in conn.cmds))
        self.assertIn("Deploy complete", out)

    def test_failed_deploy_skips_the_prune(self):
        for step in ("git fetch", "compose build", "up -d"):
            conn = _RecordingConn(fail=step)
            with self.assertRaises(RuntimeError):
                self.deploy(conn)
            self.assertFalse(any("prune" in c for c in conn.cmds), step)

    def test_failed_prune_warns_and_the_deploy_still_succeeds(self):
        conn = _RecordingConn(fail_warn="image prune")
        out = self.deploy(conn)
        self.assertIn("WARNING: `docker image prune", out)
        self.assertIn("docker builder prune -f --filter until=168h", conn.cmds)   # the other one still runs


@unittest.skipUnless(importlib.util.find_spec("fabric"), "fabric is not installed for this interpreter")
class DeployProxyHealthTests(unittest.TestCase):
    """fab deploy reloads swag after the containers are up, then checks the site and API answer 200."""

    def setUp(self):
        self.fab = _load_fabfile()
        self.fab._prod_lock = lambda conn, what: contextlib.nullcontext()
        self.fab._running_manage_commands = lambda conn: []

    def deploy(self, conn):
        self.fab._conn = lambda: contextlib.nullcontext(conn)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.fab.deploy.body(None)
        return out.getvalue()

    def test_reload_then_health_after_up_before_prune(self):
        conn = _RecordingConn()
        out = self.deploy(conn)
        up = max(i for i, c in enumerate(conn.cmds) if c.endswith("up -d"))
        reload_ = conn.cmds.index(self.fab.PROXY_RELOAD)
        curls = [i for i, c in enumerate(conn.cmds) if "curl" in c]
        prune = next(i for i, c in enumerate(conn.cmds) if "prune" in c)
        self.assertTrue(up < reload_ < min(curls) and max(curls) < prune, conn.cmds)
        self.assertEqual(len(curls), len(self.fab.HEALTH_URLS))
        for url in self.fab.HEALTH_URLS:
            self.assertTrue(any(url in conn.cmds[i] for i in curls), url)
        self.assertIn("Deploy complete", out)

    def test_failed_reload_stops_before_health_and_prune(self):
        conn = _RecordingConn(fail_warn="nginx -s reload")
        with self.assertRaises(SystemExit) as cm:
            self.deploy(conn)
        self.assertIn("swag reload failed", str(cm.exception))
        self.assertFalse(any("curl" in c or "prune" in c for c in conn.cmds))

    def test_unhealthy_url_fails_the_deploy_and_skips_the_prune(self):
        conn = _RecordingConn(fail_warn="curl")
        with self.assertRaises(SystemExit) as cm:
            self.deploy(conn)
        self.assertIn("health check failed", str(cm.exception))
        self.assertFalse(any("prune" in c for c in conn.cmds))


@unittest.skipUnless(importlib.util.find_spec("fabric"), "fabric is not installed for this interpreter")
class DeployExpectTests(unittest.TestCase):
    """fab deploy --expect <sha> deploys only when origin/main's HEAD is that commit."""

    HEAD = "61ea4790000000000000000000000000000000aa"

    def setUp(self):
        self.fab = _load_fabfile()
        self.fab._prod_lock = lambda conn, what: contextlib.nullcontext()
        self.fab._running_manage_commands = lambda conn: []

    def deploy(self, conn, **kw):
        self.fab._conn = lambda: contextlib.nullcontext(conn)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.fab.deploy.body(None, **kw)
        return out.getvalue()

    def test_matching_sha_deploys_that_commit(self):
        for expect in ("61ea479", self.HEAD, "61EA479"):
            conn = _RecordingConn(head=self.HEAD)
            out = self.deploy(conn, expect=expect)
            self.assertIn(f"git reset --hard {self.HEAD}", conn.cmds)
            self.assertIn("(as expected)", out)
            self.assertIn("Deploy complete", out)

    def test_other_head_refuses_before_any_change(self):
        conn = _RecordingConn(head="9d9176a0000000000000000000000000000000bb")
        with self.assertRaises(SystemExit) as cm:
            self.deploy(conn, expect="61ea479")
        self.assertIn("not the expected 61ea479", str(cm.exception))
        self.assertFalse(any("reset" in c or "build" in c or "up -d" in c for c in conn.cmds), conn.cmds)

    def test_bad_values_refuse_before_connecting(self):
        def no_connect():
            raise AssertionError("connected")
        for bad in (True, "61ea4", "main", "61ea479z"):
            self.fab._conn = no_connect
            with self.assertRaises(SystemExit):
                with contextlib.redirect_stdout(io.StringIO()):
                    self.fab.deploy.body(None, expect=bad)

    def test_without_expect_deploys_the_fetched_head(self):
        conn = _RecordingConn(head=self.HEAD)
        self.deploy(conn)
        self.assertIn(f"git reset --hard {self.HEAD}", conn.cmds)


def _load_py_lock():
    """backend/ncaa/prod_lock.py (pure Python), the nightly's side of the same lock."""
    spec = importlib.util.spec_from_file_location(
        "prod_lock_under_test", os.path.join(ROOT, "backend", "ncaa", "prod_lock.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class NightlyInteropTests(unittest.TestCase):
    """The nightly (Python, in the scheduler) and fab / server scripts (bash) share one lock."""

    def setUp(self):
        self.py = _load_py_lock()
        self.lock = os.path.join(tempfile.mkdtemp(), "locks", "prod")

    def sh(self, *args):
        return subprocess.run(["bash", SCRIPT, *args], capture_output=True, text=True,
                              env={**os.environ, "PROD_LOCK_DIR": self.lock})

    def test_nightly_holds_it_and_bash_sees_and_respects_it(self):
        from pathlib import Path
        token = self.py.acquire("nightly", "update_daily", Path(self.lock))
        status = self.sh("status").stdout
        self.assertIn("holder=nightly", status)
        self.assertIn("command=update_daily", status)
        self.assertEqual(self.sh("acquire", "session-A", "fab deploy").returncode, 3)
        self.assertEqual(self.sh("release", "other").returncode, 4)
        self.assertEqual(self.sh("release", token).returncode, 0)   # same format: the token works in bash

    def test_bash_holder_blocks_the_nightly(self):
        from pathlib import Path
        self.sh("acquire", "session-A", "backfill")
        self.assertIsNone(self.py.acquire("nightly", "update_daily", Path(self.lock)))
        self.assertEqual(self.py.read_info(Path(self.lock))["holder"], "session-A")

    @unittest.skipUnless(importlib.util.find_spec("fabric"), "fabric is not installed for this interpreter")
    def test_deploy_refuses_while_the_nightly_runs(self):
        from pathlib import Path
        self.py.acquire("nightly", "update_daily", Path(self.lock))
        fab = _load_fabfile()
        fab.LOCK_DIR = self.lock
        ran = []
        with self.assertRaises(SystemExit):
            with fab._prod_lock(LocalConn(), "fab deploy"):
                ran.append(True)
        self.assertEqual(ran, [])
        self.assertIn("holder=nightly", self.sh("status").stdout)


if __name__ == "__main__":
    unittest.main()
