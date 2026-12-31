"""The app's page in Home Assistant, shown through ingress."""

import html
import logging
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 8099
# Home Assistant signs users in and passes their requests on from this address.
INGRESS = "172.30.32.2"

MESSAGES = {
    "unreachable": "Our website didn't answer as expected. Please try again later.",
    "expired": "The code is no longer valid. Select Connect to get a new one.",
    "denied": "You denied the request on our website, so nothing was connected.",
    "taken": "This Home Assistant is already in another account. Remove it there first, under My homes.",
    "left": "This Home Assistant is no longer connected. The home stays in your account until you remove it on our website, under My homes.",
    "removed": "This home was removed from your account, or the connection ended. You can connect it again.",
}

LAYOUT = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
{refresh}
<title>Smart Home Mechanic</title>
<style>
:root {{ color-scheme: light dark; --text: #12233d; --muted: #3f5470; --back: #fff; --soft: #e3f1fc; --main: #1f57a8; --on-main: #fff; }}
@media (prefers-color-scheme: dark) {{ :root {{ --text: #fff; --muted: #cfe6f9; --back: #12233d; --soft: #1f3b66; --main: #8cc4f0; --on-main: #12233d; }} }}
body {{ margin: 0; background: var(--back); color: var(--text); font: 16px/1.5 system-ui, sans-serif; }}
main {{ max-width: 34rem; margin: 0 auto; padding: 2rem 1.25rem; }}
h1 {{ font-size: 1.6rem; line-height: 1.25; margin: 0 0 1rem; }}
.note {{ background: var(--soft); border-radius: .5rem; padding: .75rem 1rem; }}
.code {{ background: var(--soft); border-radius: .5rem; padding: 1.25rem 0; text-align: center; font: 700 2rem/1 ui-monospace, monospace; letter-spacing: .1em; }}
.small {{ color: var(--muted); font-size: .9rem; }}
.actions {{ display: flex; flex-wrap: wrap; gap: .75rem; margin: 1.5rem 0; }}
form {{ margin: 0; }}
a {{ color: var(--main); }}
.button {{ display: inline-block; box-sizing: border-box; border: 2px solid var(--main); border-radius: .5rem; padding: .6rem 1.2rem; background: var(--main); color: var(--on-main); font-family: inherit; font-size: 1rem; font-weight: 600; line-height: 1.3; text-decoration: none; cursor: pointer; }}
.second {{ background: none; color: var(--main); }}
</style>
</head>
<body><main>
{body}
</main></body>
</html>
"""


def button(action, label, second=False):
    style = "button second" if second else "button"
    return f'<form method="post" action="{action}"><button class="{style}">{label}</button></form>'


def link(url, label):
    return f'<a class="button" href="{html.escape(url)}" target="_blank" rel="noopener noreferrer">{label}</a>'


def render(pairing, reports_on):
    refresh = ""
    status = pairing.status
    code = pairing.code
    note = MESSAGES.get(pairing.message)
    note = f'<p class="note" role="status">{note}</p>' if note else ""
    if status == "disconnecting":
        refresh = '<meta http-equiv="refresh" content="5">'
        body = """<h1>Disconnecting</h1>
<p>We're telling our website. If it can't be reached, the app tries again every hour.</p>"""
    elif not reports_on:
        body = f"""<h1>Turn on usage reports first</h1>
{note}
<p>We can't look after a system we know nothing about, so your account needs the app's usage reports.</p>
<ol>
<li>Open the app's <strong>Configuration</strong> tab.</li>
<li>Turn on <strong>Send usage reports</strong> and save.</li>
<li>Restart the app and come back to this page.</li>
</ol>"""
    elif status == "connected":
        body = f"""<h1>Connected</h1>
<p class="note" role="status">This Home Assistant is in your account on our website.</p>
<div class="actions">{link(pairing.server + "/my-homes", "Open my homes")}{button("disconnect", "Disconnect", True)}</div>
<p class="small">On our website you can rename this home. Turning usage reports off also disconnects it.</p>"""
    elif status == "waiting" and code:
        refresh = '<meta http-equiv="refresh" content="5">'
        body = f"""<h1>Confirm it on our website</h1>
<p class="code">{html.escape(code["user_code"])}</p>
<div class="actions">{link(code["url_complete"], "Open our website")}{button("cancel", "Cancel", True)}</div>
<p>Sign in, check that the code is the same, and allow the connection. To use another device, open <strong>{html.escape(code["url"].partition("://")[2])}</strong> there and type the code.</p>
<p class="small">The code works for 30 minutes. If you create a new account, confirm your email first, then come back here and open our website again.</p>"""
    else:
        body = f"""<h1>Connect your account</h1>
{note}
<p>Connect this Home Assistant to your account on smarthomemechanic.com, so we know which home is yours.</p>
<p><strong>This links the app's usage reports to your account</strong>, including the ones it already sent. Until now, we couldn't tell whose they are. We also save the version of the app.</p>
<div class="actions">{button("connect", "Connect")}</div>
<p class="small">You can disconnect at any time, and connect the same home again later. The reports stay linked to your account until you remove the home on our website.</p>"""
    return LAYOUT.format(refresh=refresh, body=body).encode()


class Page(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def allowed(self):
        if self.client_address[0] in self.server.clients:
            return True
        self.send_error(403)
        return False

    def do_GET(self):
        if not self.allowed():
            return
        if self.path.partition("?")[0].strip("/"):
            return self.send_error(404)
        body = render(self.server.pairing, self.server.reports_on)
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if not self.allowed():
            return
        pairing = self.server.pairing
        if self.path == "/connect" and self.server.reports_on:
            pairing.connect(self.server.home)
        elif self.path == "/cancel":
            pairing.cancel()
        elif self.path == "/disconnect":
            pairing.disconnect()
        else:
            return self.send_error(404)
        # Relative, because Home Assistant puts its own path in front.
        self.send_response(303)
        self.send_header("Location", "./")
        self.send_header("Content-Length", "0")
        self.end_headers()


class PageServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, pairing, home, port=PORT, clients=(INGRESS,)):
        super().__init__(("", port), Page)
        self.pairing = pairing
        self.home = home
        self.reports_on = home is not None
        self.clients = clients

    def handle_error(self, request, client_address):
        logging.getLogger("page").warning("A request to the app's page failed", exc_info=True)
