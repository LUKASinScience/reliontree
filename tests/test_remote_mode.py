"""`watch --remote HOST`: read-only view for another device. The routes that change settings, start ChimeraX, browse folders or
switch the project answer 404; only the one extra hostname is accepted; the cookie is Secure on that name; the login code
changes with every start; no Referer is sent. Real server, real HTTP."""
import http.client
import os
import re
import socket
import subprocess
import sys
import time

import pytest

HOST = "my-mac.example.ts.net"


def _start(root, port, *extra):
    env = dict(os.environ, HOME=str(root))
    return subprocess.Popen([sys.executable, "-c", "import sys; from reliontree.cli import main; main(sys.argv[1:])",
                             "watch", str(root / "proj"), "--port", str(port), "--no-open", *extra],
                            env=env, stdout=open(root / ("out%d.txt" % port), "w"), stderr=open(root / ("err%d.txt" % port), "w"))


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _wait(root, port, proc):
    deadline = time.time() + 90
    while time.time() < deadline:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
            break
        except OSError:
            assert proc.poll() is None, (root / ("err%d.txt" % port)).read_text()[-1500:]
            time.sleep(0.2)
    for _ in range(100):
        m = re.search(r"\?k=(\S+)", (root / ("out%d.txt" % port)).read_text())
        if m:
            return m.group(1)
        time.sleep(0.1)
    pytest.fail("no login code printed")


def _get(port, path, host=None, headers=None):
    c = http.client.HTTPConnection("127.0.0.1", port)
    c.request("GET", path, headers={"Host": host or "127.0.0.1:%d" % port, **(headers or {})})
    r = c.getresponse()
    return r.status, r, r.read().decode()


@pytest.fixture(scope="module")
def remote(tmp_path_factory):
    root = tmp_path_factory.mktemp("rem")
    (root / "proj").mkdir()
    (root / "proj" / "default_pipeline.star").write_text("data_pipeline_general\n_rlnPipeLineJobCounter 1\n")
    port = _free_port()
    proc = _start(root, port, "--remote", HOST)
    code = _wait(root, port, proc)
    status, r, _ = _get(port, "/?k=" + code, host=HOST)
    cookie = r.getheader("Set-Cookie")
    yield {"port": port, "code": code, "cookie": cookie, "root": root, "out": (root / ("out%d.txt" % port)).read_text()}
    proc.kill()


def test_login_cookie_is_secure_30_days_and_strict(remote):
    c = remote["cookie"]
    assert "Secure" in c and "HttpOnly" in c and "SameSite=Strict" in c and "Max-Age=2592000" in c


def test_printed_help_names_the_https_address_and_never_funnel(remote):
    out = remote["out"]
    assert "https://%s/?k=" % HOST in out and "tailscale serve --bg" in out and "never use 'tailscale funnel'" in out


def test_routes_that_change_things_do_not_exist(remote):
    ck = {"Cookie": remote["cookie"].split(";")[0]}
    for path in ("/settings", "/settings-check", "/open-3d?x=1", "/?browse=/", "/?open=/tmp"):
        assert _get(remote["port"], path, host=HOST, headers=ck)[0] == 404, path


def test_page_has_no_chimerax_or_browse_controls(remote):
    status, r, page = _get(remote["port"], "/", host=HOST, headers={"Cookie": remote["cookie"].split(";")[0]})
    assert status == 200 and '<body class="remote">' in page
    assert "Browse project" not in page and 'onclick="openSettings()"' not in page and 'id="setCmd"' not in page and r.getheader("Referrer-Policy") == "no-referrer"


def test_only_the_named_host_and_localhost_are_accepted(remote):
    ck = {"Cookie": remote["cookie"].split(";")[0]}
    assert _get(remote["port"], "/", host="evil.example.com", headers=ck)[0] == 403
    assert _get(remote["port"], "/", host=HOST, headers={**ck, "Origin": "https://evil.example.com"})[0] == 403
    assert _get(remote["port"], "/", host=HOST, headers={**ck, "Origin": "https://" + HOST})[0] == 200


def test_login_code_changes_at_every_start(remote):
    root = remote["root"]
    port = _free_port()
    proc = _start(root, port, "--remote", HOST)
    try:
        assert _wait(root, port, proc) != remote["code"]
    finally:
        proc.kill()


def test_bad_hostname_and_missing_project_refuse_to_start(tmp_path):
    for bad in ("127.0.0.1", "a b", "http://x"):
        r = subprocess.run([sys.executable, "-c", "import sys; from reliontree.cli import main; main(sys.argv[1:])",
                            "watch", str(tmp_path), "--no-open", "--remote", bad], capture_output=True, text=True, timeout=60)
        assert r.returncode != 0 and "not a hostname" in r.stderr


def test_lan_test_is_read_only_plain_http_with_a_warning(tmp_path_factory):
    root = tmp_path_factory.mktemp("lan")
    (root / "proj").mkdir()
    (root / "proj" / "default_pipeline.star").write_text("data_pipeline_general\n_rlnPipeLineJobCounter 1\n")
    port = _free_port()
    proc = _start(root, port, "--lan-test", "127.0.0.1")
    try:
        code = _wait(root, port, proc)
        out = (root / ("out%d.txt" % port)).read_text()
        host = "127.0.0.1:%d" % port
        assert "http://%s/?k=" % host in out and "not encrypted" in out
        _, r, _ = _get(port, "/?k=" + code, host=host)
        cookie = r.getheader("Set-Cookie")
        assert "Secure" not in cookie and "HttpOnly" in cookie             # plain http: a Secure cookie would never come back
        assert _get(port, "/settings", host=host, headers={"Cookie": cookie.split(";")[0]})[0] == 404
        ck = {"Cookie": cookie.split(";")[0]}
        st, _, body = _get(port, "/phone", host=host, headers=ck)      # this client is the computer itself
        assert st == 200 and "<svg" in body and "Scan with your phone" in body
        assert _get(port, "/phone?frag=1", host=host, headers=ck)[2] != body      # a fresh single-use code each time
        assert 'id="qrDock"' in _get(port, "/", host=host, headers=ck)[2]
        assert _get(port, "/", host="evil.example.com", headers={"Cookie": cookie.split(";")[0]})[0] == 403
    finally:
        proc.kill()


def test_lan_test_refuses_public_or_bad_addresses(tmp_path):
    for bad in ("8.8.8.8", "0.0.0.0", "wifi"):
        r = subprocess.run([sys.executable, "-c", "import sys; from reliontree.cli import main; main(sys.argv[1:])",
                            "watch", str(tmp_path), "--no-open", "--lan-test", bad], capture_output=True, text=True, timeout=60)
        assert r.returncode != 0 and ("not a private" in r.stderr or "not an IPv4" in r.stderr), bad


def test_login_codes_single_use_timed_or_reusable(tmp_path):
    import argparse
    import threading
    from reliontree.cli import make_server
    root = tmp_path / "proj"
    root.mkdir()
    (root / "default_pipeline.star").write_text("data_pipeline_general\n_rlnPipeLineJobCounter 1\n")
    srv, _ = make_server(argparse.Namespace(project=str(root), port=0, interval=10, no_open=True, remote=None, lan_test=None))
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        k = lambda **kw: srv.login_url(**kw).split("k=")[1]
        timed, once, dead = k(ttl=300), k(once=True), k(ttl=-1)
        hit = lambda c: _get(port, "/?k=" + c)[0]
        assert (hit(timed), hit(timed)) == (302, 302)       # a phone may load a scanned link twice
        assert (hit(once), hit(once)) == (302, 403)
        assert hit(dead) == 403
    finally:
        srv.shutdown()
