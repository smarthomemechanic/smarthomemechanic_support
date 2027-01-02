"""The app's page in Home Assistant, shown through ingress."""

import html
import logging
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 8099
# Home Assistant signs users in and passes their requests on from this address.
INGRESS = "172.30.32.2"


def configuration_tab():
    """Return the path of the app's Configuration tab in Home Assistant 2026.2 and newer.

    The app's full name starts with a hash of its repository's address. The
    Supervisor uses it as the host name, with dashes instead of underscores.
    """
    return f"/config/app/{socket.gethostname().replace('-', '_')}/config"


# The kind of Home Assistant alert, and its text.
MESSAGES = {
    "unreachable": ("error", "Our website didn't answer as expected. Please try again later."),
    "expired": ("warning", "The code is no longer valid. Select Connect to get a new one."),
    "denied": ("warning", "You denied the request on our website, so nothing was connected."),
    "taken": ("warning", "This Home Assistant is already in another account. Remove it there first, under My homes."),
    "left": ("info", "This Home Assistant is no longer connected. The home stays in your account until you remove it on our website, under My homes."),
    "removed": ("warning", "This home was removed from your account, or the connection ended. You can connect it again."),
}

# Material Design Icons, the ones Home Assistant uses in its alerts.
ICONS = {
    "info": "M11,9H13V7H11M12,20C7.59,20 4,16.41 4,12C4,7.59 7.59,4 12,4C16.41,4 20,7.59 20,12C20,16.41 16.41,20 12,20M12,2A10,10 0 0,0 2,12A10,10 0 0,0 12,22A10,10 0 0,0 22,12A10,10 0 0,0 12,2M11,17H13V11H11V17Z",
    "warning": "M12,2L1,21H23M12,6L19.53,19H4.47M11,10V14H13V10M11,16V18H13V16",
    "error": "M11,15H13V17H11V15M11,7H13V13H11V7M12,2C6.47,2 2,6.5 2,12A10,10 0 0,0 12,22A10,10 0 0,0 22,12A10,10 0 0,0 12,2M12,20A8,8 0 0,1 4,12A8,8 0 0,1 12,4A8,8 0 0,1 20,12A8,8 0 0,1 12,20Z",
    "success": "M20,12A8,8 0 0,1 12,20A8,8 0 0,1 4,12A8,8 0 0,1 12,4C12.76,4 13.5,4.11 14.2,4.31L15.77,2.74C14.61,2.26 13.34,2 12,2A10,10 0 0,0 2,12A10,10 0 0,0 12,22A10,10 0 0,0 22,12M7.91,10.08L6.5,11.5L11,16L21,6L19.59,4.58L11,13.17L7.91,10.08Z",
}

# Looks like Home Assistant's own pages: same variables, cards, alerts and
# buttons. The values here are its default theme. The script replaces them with
# the ones in use, because CSS variables don't reach into a frame.
LAYOUT = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<!--refresh-->
<title>Smart Home Mechanic</title>
<style>
@font-face { font-family: Roboto; font-weight: 400; src: url(/static/fonts/roboto/Roboto-Regular.woff2) format("woff2"); }
@font-face { font-family: Roboto; font-weight: 500; src: url(/static/fonts/roboto/Roboto-Medium.woff2) format("woff2"); }
@font-face { font-family: Roboto; font-weight: 700; src: url(/static/fonts/roboto/Roboto-Bold.woff2) format("woff2"); }
:root {
  --primary-color: #009ac7;
  --primary-text-color: #141414;
  --secondary-text-color: #5e5e5e;
  --primary-background-color: #fafafa;
  --secondary-background-color: #e5e5e5;
  --card-background-color: #fff;
  --divider-color: rgba(0, 0, 0, .12);
  --info-color: #039be5;
  --success-color: #43a047;
  --warning-color: #ffa600;
  --error-color: #db4437;
  --app-header-background-color: var(--card-background-color);
  --app-header-text-color: var(--primary-text-color);
  --ha-color-fill-primary-loud-resting: var(--primary-color);
  --ha-color-fill-primary-loud-hover: #006787;
  --ha-color-on-primary-loud: #fff;
  --ha-color-fill-danger-quiet-hover: #ffdedc;
  --ha-color-on-danger-normal: #b30532;
  --ha-color-fill-primary-quiet-hover: #dff3fc;
  --ha-color-on-primary-normal: var(--primary-color);
}
@media (prefers-color-scheme: dark) {
  :root {
    --primary-text-color: #e1e1e1;
    --secondary-text-color: #9b9b9b;
    --primary-background-color: #111;
    --secondary-background-color: #282828;
    --card-background-color: #1c1c1c;
    --divider-color: rgba(225, 225, 225, .12);
    --ha-color-fill-danger-quiet-hover: #3e0913;
    --ha-color-on-danger-normal: #f3676c;
    --ha-color-fill-primary-quiet-hover: #002e3e;
    --ha-color-on-primary-normal: #37c8fd;
  }
}
body { margin: 0; background: var(--primary-background-color); color: var(--primary-text-color); font: 400 var(--ha-font-size-m, 14px)/1.6 var(--ha-font-family-body, Roboto, Noto, sans-serif); -webkit-font-smoothing: antialiased; }
header { display: flex; align-items: center; box-sizing: border-box; height: var(--header-height, 56px); padding: 0 24px; background: var(--app-header-background-color); color: var(--app-header-text-color); border-bottom: var(--app-header-border-bottom, 1px solid var(--divider-color)); font-size: var(--ha-font-size-xl, 20px); }
.titled header { display: none; }
main { max-width: 600px; margin: 0 auto; padding: 28px 16px 24px; }
.card { background: var(--ha-card-background, var(--card-background-color)); border: var(--ha-card-border-width, 1px) solid var(--ha-card-border-color, var(--divider-color)); border-radius: var(--ha-card-border-radius, 12px); box-shadow: var(--ha-card-box-shadow, none); }
h1 { margin: 0; padding: 12px 16px 16px; color: var(--ha-card-header-color, var(--primary-text-color)); font-size: var(--ha-card-header-font-size, 24px); font-weight: 400; line-height: 2; }
.content { padding: 0 16px 16px; }
.content > * { margin: 16px 0 0; }
.content > :first-child { margin-top: 0; }
ol { padding-inline-start: 20px; }
a:not(.button) { color: var(--primary-color); }
.small { color: var(--secondary-text-color); }
.alert { position: relative; display: flex; align-items: center; gap: 8px; padding: 8px; line-height: normal; }
.alert::after { position: absolute; inset: 0; border-radius: 4px; background: var(--kind); opacity: .12; pointer-events: none; content: ""; }
.alert svg { flex: none; width: 24px; height: 24px; fill: var(--kind); }
.code { padding: 16px; border-radius: 8px; background: var(--secondary-background-color); text-align: center; font: 500 28px/1.2 var(--ha-font-family-code, monospace); letter-spacing: .1em; }
.actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 8px; padding: 8px; border-top: 1px solid var(--divider-color); }
form { margin: 0; }
.button { display: inline-flex; align-items: center; box-sizing: border-box; min-height: 40px; padding: 0 16px; border: 0; border-radius: var(--ha-button-border-radius, 9999px); background: var(--ha-color-fill-primary-loud-resting); color: var(--ha-color-on-primary-loud); font: 500 var(--ha-font-size-m, 14px)/1 var(--ha-font-family-body, Roboto, Noto, sans-serif); text-decoration: none; cursor: pointer; }
.button:hover { background: var(--ha-color-fill-primary-loud-hover); }
.button:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 2px; }
.plain { background: none; color: var(--ha-color-on-primary-normal); }
.plain:hover { background: var(--ha-color-fill-primary-quiet-hover); }
.danger { background: none; color: var(--ha-color-on-danger-normal); }
.danger:hover { background: var(--ha-color-fill-danger-quiet-hover); }
</style>
<script>
(() => {
  const own = document.documentElement;
  const names = ["primary-color", "primary-text-color", "secondary-text-color", "primary-background-color", "secondary-background-color", "card-background-color", "divider-color", "info-color", "success-color", "warning-color", "error-color", "header-height", "app-header-background-color", "app-header-text-color", "app-header-border-bottom", "ha-card-background", "ha-card-border-width", "ha-card-border-color", "ha-card-border-radius", "ha-card-box-shadow", "ha-card-header-color", "ha-card-header-font-size", "ha-button-border-radius", "ha-font-family-body", "ha-font-family-code", "ha-font-size-m", "ha-font-size-xl", "ha-color-fill-primary-loud-resting", "ha-color-fill-primary-loud-hover", "ha-color-on-primary-loud", "ha-color-fill-primary-quiet-hover", "ha-color-on-primary-normal", "ha-color-fill-danger-quiet-hover", "ha-color-on-danger-normal"];
  const follow = () => {
    const theme = parent.getComputedStyle(parent.document.documentElement);
    for (const name of names) {
      const value = theme.getPropertyValue("--" + name).trim();
      if (value) own.style.setProperty("--" + name, value);
      else own.style.removeProperty("--" + name);
    }
    // On narrow screens Home Assistant shows its own bar with the app's name.
    own.classList.toggle("titled", !!frameElement.previousElementSibling);
  };
  try {
    if (parent === window) return;
    follow();
    new MutationObserver(follow).observe(parent.document.documentElement, { attributes: true });
    addEventListener("resize", follow);
  } catch (error) {
    // Not inside Home Assistant's interface: the default theme stays.
  }
})();
</script>
</head>
<body>
<header>Smart Home Mechanic</header>
<main><div class="card">
<!--body-->
</div></main>
</body>
</html>
"""


def button(action, label, style=""):
    return f'<form method="post" action="{action}"><button class="{f"button {style}".strip()}">{label}</button></form>'


def link(url, label):
    return f'<a class="button" href="{html.escape(url)}" target="_blank" rel="noopener noreferrer">{label}</a>'


def alert(kind, text):
    return f'''<div class="alert" role="status" style="--kind: var(--{kind}-color)"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="{ICONS[kind]}"/></svg><div>{text}</div></div>'''


def card(title, content, actions=""):
    actions = f'\n<div class="actions">{actions}</div>' if actions else ""
    return f'<h1>{title}</h1>\n<div class="content">\n{content}\n</div>{actions}'


def render(pairing, reports_on):
    refresh = ""
    status = pairing.status
    code = pairing.code
    note = alert(*MESSAGES[pairing.message]) if pairing.message in MESSAGES else ""
    if status == "disconnecting":
        refresh = '<meta http-equiv="refresh" content="5">'
        body = card("Disconnecting", """<p>We're telling our website. If it can't be reached, the app tries again every hour.</p>""")
    elif not reports_on:
        body = card("Turn on usage reports first", f"""{note}
<p>We can't look after a system we know nothing about, so your account needs the app's usage reports.</p>
<ol>
<li>Open the app's <a href="{html.escape(configuration_tab())}" target="_top">Configuration tab</a>.</li>
<li>Turn on <strong>Send usage reports</strong> and save.</li>
<li>Restart the app and come back to this page.</li>
</ol>""")
    elif status == "connected":
        # Until the website answers whether the home is still there.
        refresh = '<meta http-equiv="refresh" content="2">' if pairing.checking else ""
        body = card("Connected", f"""{alert("success", "This Home Assistant is in your account on our website.")}
<p class="small">On our website you can rename this home. Turning usage reports off also disconnects it.</p>""",
            button("disconnect", "Disconnect", "danger") + link(pairing.server + "/my-homes", "Open my homes"))
    elif status == "waiting" and code:
        refresh = '<meta http-equiv="refresh" content="5">'
        body = card("Confirm it on our website", f"""<p class="code">{html.escape(code["user_code"])}</p>
<p>Sign in, check that the code is the same, and allow the connection. To use another device, open <strong>{html.escape(code["url"].partition("://")[2])}</strong> there and type the code.</p>
<p class="small">The code works for 30 minutes. If you create a new account, confirm your email first, then come back here and open our website again.</p>""",
            button("cancel", "Cancel", "plain") + link(code["url_complete"], "Open our website"))
    else:
        body = card("Connect your account", f"""{note}
<p>Connect this Home Assistant to your account on smarthomemechanic.com, so we know which home is yours.</p>
<p><strong>This links the app's usage reports to your account</strong>, including the ones it already sent. Until now, we couldn't tell whose they are. We also save the version of the app, whether it has an update, and whether Start on boot, Watchdog, Auto update and Show in sidebar are on for it.</p>
<p class="small">You can disconnect at any time, and connect the same home again later. The reports stay linked to your account until you remove the home on our website.</p>""",
            button("connect", "Connect"))
    return LAYOUT.replace("<!--refresh-->", refresh).replace("<!--body-->", body).encode()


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
        self.server.pairing.check()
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
