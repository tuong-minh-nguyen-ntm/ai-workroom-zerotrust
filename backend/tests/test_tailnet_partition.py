"""Security & Partition Tests for Two-Tailnet Architecture:
1) Private Admin Tailnet (`admin@example.com` / `admin.example.ts.net`) -> FULL ADMIN for authenticated Tailnet peers.
2) Shared Public Tailnet (`shared@example.com` / `shared.example.ts.net`) -> ZERO ADMIN for all remote peers (even if caller_device_id is spoofed).
"""
from __future__ import annotations

import pytest

from app.core import macos_controller, tailscale_manager
from app.db import DB as Database


class _FakeSubprocessResult:
    def __init__(self, stdout: str, returncode: int = 0):
        self.stdout = stdout
        self.stderr = ""
        self.returncode = returncode


ADMIN_TAILNET_JSON = """
{
  "BackendState": "Running",
  "MagicDNSSuffix": "admin.example.ts.net",
  "CurrentTailnet": {
    "Name": "admin@example.com",
    "MagicDNSSuffix": "admin.example.ts.net",
    "StableID": "TS_ADMIN_EXAMPLE"
  },
  "Self": {
    "ID": "node-mac-host",
    "HostName": "MacBook-Pro-Admin",
    "DNSName": "macbook-pro-admin.admin.example.ts.net.",
    "OS": "macOS",
    "TailscaleIPs": ["100.64.0.10", "fd7a:115c:a1e0::10"],
    "Online": true
  },
  "Peer": {
    "nodekey:iphone": {
      "ID": "node-iphone-admin",
      "HostName": "localhost",
      "DNSName": "iphone172.admin.example.ts.net.",
      "OS": "iOS",
      "TailscaleIPs": ["100.64.0.20", "fd7a:115c:a1e0::20"],
      "Online": true
    },
    "nodekey:ipad": {
      "ID": "node-ipad-admin",
      "HostName": "localhost",
      "DNSName": "ipad161.admin.example.ts.net.",
      "OS": "iOS",
      "TailscaleIPs": ["100.64.0.21"],
      "Online": true
    },
    "nodekey:revoked1": {
      "ID": "revoked-node-1",
      "HostName": "revoked-desktop",
      "DNSName": "revoked-desktop.admin.example.ts.net.",
      "OS": "windows",
      "TailscaleIPs": ["100.64.0.98"],
      "Online": true
    },
    "nodekey:revoked2": {
      "ID": "revoked-node-2",
      "HostName": "revoked-laptop",
      "DNSName": "revoked-laptop.admin.example.ts.net.",
      "OS": "macOS",
      "TailscaleIPs": ["100.64.0.99"],
      "Online": true
    }
  }
}
"""

SHARED_TAILNET_JSON = """
{
  "BackendState": "Running",
  "MagicDNSSuffix": "shared.example.ts.net",
  "CurrentTailnet": {
    "Name": "shared@example.com",
    "MagicDNSSuffix": "shared.example.ts.net",
    "StableID": "TS_SHARED_EXAMPLE"
  },
  "Self": {
    "ID": "node-mac-shared",
    "HostName": "MacBook-Pro-M4-Pro",
    "DNSName": "macbook-pro-m4-pro.shared.example.ts.net.",
    "OS": "macOS",
    "TailscaleIPs": ["100.64.1.10"],
    "Online": true
  },
  "Peer": {
    "nodekey:ext1": {
      "ID": "node-ext-1",
      "HostName": "iphone172",
      "DNSName": "iphone172.shared.example.ts.net.",
      "OS": "iOS",
      "TailscaleIPs": ["100.64.1.34"],
      "Online": true
    },
    "nodekey:ext2": {
      "ID": "n2dVtrEv6s11CNTRL",
      "HostName": "16PRM",
      "DNSName": "16prm.shared.example.ts.net.",
      "OS": "iOS",
      "TailscaleIPs": ["100.64.1.77"],
      "Online": true
    }
  }
}
"""


@pytest.fixture(autouse=True)
def _auto_reset_ts_cache():
    _reset_ts_cache()
    yield
    _reset_ts_cache()


def _reset_ts_cache():
    tailscale_manager._ts_cache.update(
        ts=0.0,
        raw=None,
        tailnet_name="",
        tailnet_zone="unknown",
        magic_dns="",
        admin_peer_ips=set(),
        all_peer_ips=set(),
        host_ips={"127.0.0.1", "::1", "localhost", "testclient"},
    )


def test_private_admin_tailnet_grants_full_admin_to_all_peers(tmp_path, monkeypatch):
    _reset_ts_cache()
    db = Database(tmp_path / "admin_ts.db")
    monkeypatch.setattr(tailscale_manager, "find_cli", lambda: "/usr/local/bin/tailscale")
    monkeypatch.setattr(tailscale_manager, "_run_cli", lambda *a, **kw: _FakeSubprocessResult(ADMIN_TAILNET_JSON))

    # 1. iPhone 16 Pro Max connecting over public network via Admin Tailnet IP (even with HostName="localhost")
    st_iphone = tailscale_manager.get_status(db, client_ip="100.64.0.20", simulated_device_id="random-id")
    assert st_iphone["tailnet_zone"] == "admin_private"
    assert st_iphone["tailnet_name"] == "admin@example.com"
    assert st_iphone["workroom_tailscale_url"] == "http://100.64.0.10:4173"
    assert st_iphone["workroom_magicdns_url"] == "http://macbook-pro-admin.admin.example.ts.net:4173"
    assert st_iphone["caller"]["is_admin"] is True
    assert st_iphone["caller"]["can_control_macos"] is True
    assert st_iphone["caller"]["can_toggle_tailscale"] is True
    assert "iPhone 16 Pro Max" in st_iphone["caller"]["display_name"]

    # 2. Secondary iPad on Admin Tailnet ALSO receives full admin rights
    st_ipad = tailscale_manager.get_status(db, client_ip="100.64.0.21")
    assert st_ipad["caller"]["is_admin"] is True

    # 3. Both macOS control permission and 30 FPS fast screen permission succeed over Admin Tailnet IPv4, Dual-Stack ::ffff: IPv4, & IPv6
    caller = macos_controller.verify_macos_control_permission(db, "::ffff:100.64.0.20", "any")
    assert caller["is_admin"] is True
    assert "iPhone 16 Pro Max" in caller["display_name"]
    macos_controller.verify_fast_screen_permission("100.64.0.20", "any")
    macos_controller.verify_fast_screen_permission("::ffff:100.64.0.20", "any")
    macos_controller.verify_fast_screen_permission("fd7a:115c:a1e0::20", "any")

    # 4. Revoked devices are absent from devices and 403-blocked
    dev_ids = {d["id"] for d in st_iphone["devices"]}
    assert "revoked-node-1" not in dev_ids
    assert "revoked-node-2" not in dev_ids
    for rev_ip in ("100.64.0.98", "::ffff:100.64.0.98", "100.64.0.99"):
        assert tailscale_manager.is_revoked_ip(rev_ip) is True
        with pytest.raises(PermissionError):
            macos_controller.verify_macos_control_permission(db, rev_ip, "macbook-pro-m4-pro")
        with pytest.raises(PermissionError):
            macos_controller.verify_fast_screen_permission(rev_ip, "macbook-pro-m4-pro")


def test_shared_public_tailnet_strictly_denies_all_remote_admin(tmp_path, monkeypatch):
    _reset_ts_cache()
    db = Database(tmp_path / "shared_ts.db")
    monkeypatch.setattr(tailscale_manager, "find_cli", lambda: "/usr/local/bin/tailscale")
    monkeypatch.setattr(tailscale_manager, "_run_cli", lambda *a, **kw: _FakeSubprocessResult(SHARED_TAILNET_JSON))

    # Even if a peer on shared_public has HostName="16PRM" AND passes admin caller_device_id="n2dVtrEv6s11CNTRL"
    st_shared = tailscale_manager.get_status(
        db,
        client_ip="100.64.1.77",
        simulated_device_id="n2dVtrEv6s11CNTRL",
    )
    assert st_shared["tailnet_zone"] == "shared_public"
    assert st_shared["caller"]["is_admin"] is False
    assert st_shared["caller"]["can_control_macos"] is False
    assert st_shared["caller"]["can_toggle_tailscale"] is False

    # Every non-self peer in devices list must have is_admin == False on shared_public
    remote_admins = [d for d in st_shared["devices"] if not d["is_self"] and d["is_admin"]]
    assert remote_admins == []

    # macOS remote control & 30 FPS screen mirror MUST raise PermissionError (403)
    with pytest.raises(PermissionError):
        macos_controller.verify_macos_control_permission(db, "100.64.1.77", "n2dVtrEv6s11CNTRL")
    with pytest.raises(PermissionError):
        macos_controller.verify_fast_screen_permission("100.64.1.77", "n2dVtrEv6s11CNTRL")
    with pytest.raises(PermissionError):
        tailscale_manager.toggle_tailscale(db, False, client_ip="100.64.1.34", caller_device_id="macbook-pro-m4-pro")

    # Meanwhile, direct localhost (127.0.0.1) on the MacBook itself still retains host admin
    st_host = tailscale_manager.get_status(db, client_ip="127.0.0.1")
    assert st_host["caller"]["is_admin"] is True
