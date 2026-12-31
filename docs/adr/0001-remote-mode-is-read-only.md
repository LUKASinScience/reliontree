# Remote mode is read-only and absent routes, not hidden ones

reliontree reaches phones and tablets through an opt-in Remote mode. Local mode stays as it is.

In Remote mode the server leaves out the routes that change settings, start ChimeraX, browse folders or switch projects, so they answer 404. They are not just hidden in the page. Only one hostname is allowed, access is by private connection only, and no third-party service receives job names, numbers or images.

Why: a logged-in page in Local mode carries a token that can change settings that run shell commands. Opening that server to other devices would turn a leaked link into remote code execution.

Considered and rejected for now: a public tunnel (Cloudflare, ngrok), push messages through outside services, and streaming a ChimeraX session. Each adds reach but moves data or attack surface outside the owner's devices.

Phones and tablets get no app of their own. They open reliontree in the browser; the desktop app stays for Mac and PC.
