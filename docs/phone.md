# Phone and tablet

Follow a RELION project from a phone or tablet. It runs in the browser of the device: no app, and no ChimeraX on the
phone (ChimeraX exists only for desktop computers). The computer keeps running reliontree; the phone is a read-only window.

## What you get

- **Phone:** the job list is the start page, with state, iteration, resolution and particle count on each card.
  The **Tree** button opens the job tree, **← Jobs** goes back. Pan with one finger, zoom with two.
- **Tablet:** the same two-pane layout as on the desktop, with touch-sized buttons.
- **3D:** the built-in viewer works on the phone (96 voxels on a phone, 128 on a tablet). Very large maps can run
  out of memory on older iPhones; lower the detail in the viewer if the page reloads.
- **Read-only:** no ChimeraX buttons, no settings, no project browser, no changes of any kind. Those routes do not
  exist in this mode.

<div class="grid" markdown>
![Job list on a phone](assets/screenshot-phone-jobs.png){ width="240" }
![Job tree on a phone](assets/screenshot-phone-tree.png){ width="240" }
</div>

*Left: the job list, the start page on a phone. Right: the job tree behind the **Tree** button. Demo project.*

## At home: same Wi-Fi (short test)

```bash
reliontree watch <project> --port 8922 --lan-test <wifi-ip-of-this-computer>
```

Use the Wi-Fi address of the computer (`ipconfig getifaddr en0` on macOS), not a VPN address. Then:

1. Open the second printed address **on the computer**. A **Phone** card with a QR code sits at the top right.
2. Scan it with the phone camera. Phone and computer must be on the same Wi-Fi.
3. The **×** on the card turns the QR code off; the **Phone** button brings it back.

![The Phone QR card at the top right of the desktop view](assets/screenshot-phone-qr.png)

The connection is plain http, so use it only for a short test at home with data you can show anyone. Every start makes a
new login code, and every QR code works once. If the phone cannot connect, the router may isolate Wi-Fi clients.

!!! note "macOS firewall"
    If the page never loads and the terminal prints `Bad file descriptor`, the macOS firewall blocks incoming
    connections for that Python. Allow it in System Settings → Network → Firewall → Options, or start reliontree with
    the system Python (`/usr/bin/python3`).

## Away from home: a private connection

```bash
reliontree watch <project> --remote <hostname>
```

`<hostname>` is the name the phone uses to reach the computer. reliontree then accepts exactly that host and prints
the address and a QR code. Two ways to make that name reachable, both private:

- **Tailscale** (free for personal, non-commercial use): `tailscale serve --bg http://127.0.0.1:<port>`.
  Never use `tailscale funnel`: it makes the page public.
- **SSH tunnel:** `ssh -L <port>:127.0.0.1:<port> <computer>` from a device that can run it, then open
  `http://localhost:<port>/`.

Remote mode sets a cookie that is HttpOnly, SameSite=Strict and Secure on the https name, valid for 30 days but void
after a restart (the login code changes with each start).

## Keeping the computer awake

A locked screen does **not** stop reliontree. Sleeping does. On macOS reliontree holds the computer awake while it runs
(`caffeinate`), but closing the lid still puts a laptop to sleep unless it is in clamshell mode (power, external
display and keyboard). Leave the lid open, or run reliontree on a machine that does not sleep.

## Several users

Each start has its own login code and token, and the cookie name carries the port. Colleagues on the same Wi-Fi do not
interfere, and a code from another run opens nothing. Two runs on one computer need different `--port` values;
reliontree says so when a port is taken.

## What to keep in mind

- The login code is the key. Do not share the QR code or the terminal window.
- A phone in the background pauses the page; it catches up when you open it again.
- Not for private or unpublished data over `--lan-test`.
