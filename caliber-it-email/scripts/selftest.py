#!/usr/bin/env python3
"""Offline check of it_mail.py: spec checks, wording check, HTML, Graph payload, send flow. No network."""
import contextlib, copy, io, json, os, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True
import it_mail as m  # noqa: E402

spec = json.loads((HERE.parent / "assets" / "example.json").read_text())


def fails(s, needle, **kw):
    errs = m.check(s, **kw)
    assert any(needle in e for e in errs), f"expected an error with {needle!r}, got {errs}"


def exits(fn, needle, code=1):
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            fn()
    except SystemExit as e:
        assert e.code == code and needle in err.getvalue(), f"expected exit {code} with {needle!r}: {e.code} {err.getvalue()}"
        return
    raise AssertionError(f"expected an exit with {needle!r}")


# The worked example passes; it can never really be sent without --external (example.com).
assert m.check(spec, sending=True, external=True) == [], m.check(spec, sending=True, external=True)
fails(spec, "outside @calibercompletions.com", sending=True)
assert m.check({**spec, "to": [], "cc": ["a@calibercompletions.com"]}, sending=True) == []  # cc alone is enough

# Wording check: filler, dashes, emoji, markup; whole words; --allow takes the whole word.
bad = copy.deepcopy(spec)
bad["intro"] = ["I hope this email finds you well — we're excited to leverage it ⏰", "See [here](javascript:x)"]
for needle in ("finds you", "dash used", "excited", "'leverage'", "emoji", "unfinished markup"):
    fails(bad, needle)
w = copy.deepcopy(spec)
w["intro"] = ["You need elevated rights within today's window; reach outside the VPN. Print in landscape mode."]
assert m.check(w) == [f"intro[0]: 'elevated' reads as filler -> say what improves"], m.check(w)
assert m.check(w, allow=["Elevated"]) == []
fails({**spec, "subject": "**Now** set up MFA"}, "shown as plain text")
fails({**spec, "intro": ["Read [the guide](https://x.example/a_(v2).pdf)."]}, "unfinished markup")
fails({**spec, "action": {"button": {"label": "Press this button to start the whole setup now", "url": "https://x.example"}}},
      "over 30 characters")

# Spec shape checks: wrong types are reported, never a crash.
for broken, needle in [
    ({"too": []}, "unknown key 'too'"), ({"to": None}, "'to' must be a list"), ({"cc": 5}, "'cc' must be a list"),
    ({"to": ["you@example.com\n"]}, "'to' must be a list"), ({"to": ["a@b..com"]}, "'to' must be a list"),
    ({"to": [f"p{i}@example.com" for i in range(11)]}, "more than 10"),
    ({"action": {"title": "x"}}, "needs 'steps' or a 'button'"), ({"action": {"title": 0, "steps": ["a"]}}, "action.title"),
    ({"action": {"button": {"label": "Go", "url": "http://x.example"}}}, "must start with https://"),
    ({"action": {"steps": "one string"}}, "list of text"),
    ({"action": {"steps": ["a"], "confirm": {"label": "Done", "subject": "s", "body": "x"}}}, "unknown key 'body'"),
    ({"action": {"steps": ["a"], "confirm": {"label": "Done", "subject": "s", "note": []}}}, "action.confirm.note"),
    ({"sections": [{"title": "t", "blocks": [{"type": ["p"]}]}]}, "'type' must be one of"),
    ({"sections": [{"title": "t", "blocks": [{"type": "details", "rows": 5}]}]}, "[label, value] pairs"),
    ({"sections": [{"title": "t", "blocks": [{"type": "p", "text": "x", "txt": "y"}]}]}, "unknown key 'txt'"),
    ({"sections": [{"title": "t", "blocks": [{"type": "button", "label": "Go", "url": "https://x.example", "u": 1}]}]},
     "unknown key 'u'"),
    ({"subject": "x" * 79}, "over 78"),
]:
    fails({**spec, **broken}, needle, sending=True, external=True)
assert m.valid_email("o'brien@calibercompletions.com")

# HTML: escaped text, safe links only, no bold inside a URL, Outlook button, inline logo, prefilled reply.
assert "&lt;script&gt;" in m.fmt("<script>") and "<script>" not in m.fmt("<script>")
assert m.fmt("[**a**](https://x.example/?q=1&r=**2**)") == (
    f'<a href="https://x.example/?q=1&amp;r=**2**" style="color:{m.LINK};text-decoration:underline;"><strong>a</strong></a>')
assert "<a" not in m.fmt("[a](javascript:alert(1))")
page = m.build_html(spec, f"cid:{m.LOGO_CID}")
for needle in ('src="cid:caliber-logo"', "<v:rect", 'href="https://aka.ms/mfasetup"', "Action needed · by Friday, Dec 12",
               "mailto:juanito@calibercompletions.com?subject=Done%3A%20Authenticator%20set%20up", m.RED):
    assert needle in page, needle
assert "mailto:o%27brien@calibercompletions.com?" in m.build_html({**spec, "reply_to": ["o'brien@calibercompletions.com"]}, "x")

# Graph payload: a test send goes to one address only, marked; the logo rides inline.
full = {**spec, "cc": ["c@example.com"], "bcc": ["b@example.com"], "reply_to": ["r@example.com"]}
t = m.payload(full, "<p>x</p>", test_to="me@example.com")["message"]
assert t["subject"].startswith("[TEST] ") and [r["emailAddress"]["address"] for r in t["toRecipients"]] == ["me@example.com"]
assert "ccRecipients" not in t and "bccRecipients" not in t and t["replyTo"][0]["emailAddress"]["address"] == "r@example.com"
att = t["attachments"][0]
assert att["isInline"] is True and att["contentId"] == m.LOGO_CID and att["@odata.type"] == "#microsoft.graph.fileAttachment"
real = m.payload(full, "<p>x</p>")
assert real["saveToSentItems"] is True and real["message"]["bccRecipients"][0]["emailAddress"]["address"] == "b@example.com"

# Credentials: a config file others can read is refused; a private one is used.
with tempfile.TemporaryDirectory() as d:
    m.CONFIG = Path(d) / "graph.env"
    m.CONFIG.write_text("export GRAPH_TENANT_ID=t\nGRAPH_CLIENT_ID='c'\nGRAPH_CLIENT_SECRET=s3cr3t\n")
    os.chmod(m.CONFIG, 0o644)
    exits(m.creds, "chmod 600")
    os.chmod(m.CONFIG, 0o600)
    for k in ("GRAPH_TENANT_ID", "GRAPH_CLIENT_ID", "GRAPH_CLIENT_SECRET"):
        os.environ.pop(k, None)
    assert m.creds() == ("t", "c", "s3cr3t")

    # Send flow with a fake HTTP layer: token, then sendMail as the IT mailbox.
    calls = []

    def fake(*answers):
        queue = list(answers)

        def post(url, data, headers):
            calls.append((url, data))
            return (200, b'{"access_token":"tok"}', {}) if "login.microsoftonline.com" in url else queue.pop(0)
        return post

    m.post = fake((202, b"", {}))
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        m.send(spec, None)
    assert out.getvalue().startswith("SENT from juanito@calibercompletions.com to you@example.com"), out.getvalue()
    assert calls[1][0] == "https://graph.microsoft.com/v1.0/users/juanito%40calibercompletions.com/sendMail"
    assert json.loads(calls[1][1])["message"]["toRecipients"] == [{"emailAddress": {"address": "you@example.com"}}]
    m.time.sleep = lambda s: None
    m.post = fake((429, b"", {"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"}), (202, b"", {}))  # date form: no crash
    with contextlib.redirect_stdout(io.StringIO()):
        m.send(spec, None)
    m.post = fake((403, b'{"error":{"code":"ErrorAccessDenied","message":"Access is denied."}}', {}))
    exits(lambda: m.send(spec, None), "SETUP.md step 3")
    m.post = fake((None, b"timed out", {}))
    exits(lambda: m.send(spec, None), "OUTCOME UNKNOWN", code=2)
    m.post = fake((503, b"", {}))
    exits(lambda: m.send(spec, None), "Check Sent Items", code=2)
    m.post = lambda url, data, headers: (401, b'{"error":"invalid_client","error_description":"AADSTS7000215: bad"}', {})
    try:
        with contextlib.redirect_stderr(io.StringIO()) as err:
            m.send(spec, None)
    except SystemExit:
        assert "invalid_client" in err.getvalue() and "s3cr3t" not in err.getvalue() and "Nothing was sent" in err.getvalue()

print("selftest OK")
