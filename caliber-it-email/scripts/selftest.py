#!/usr/bin/env python3
"""Offline check of it_mail.py: spec checks, wording check, HTML, the MIME message, the SMTP relay
(against a fake smtplib) and how send() reads each outcome. No network, no mail sent."""
import contextlib, copy, email, email.policy, io, json, smtplib, subprocess, sys, tempfile, types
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
internal = {**spec, "to": [], "cc": ["a@calibercompletions.com"], "reply_to": ["it@calibercompletions.com"]}
assert m.check(internal, sending=True) == []  # cc alone is enough
fails({k: v for k, v in spec.items() if k != "reply_to"}, "'reply_to' is required")
fails({**spec, "bcc": [f"p{i}@example.com" for i in range(50)]}, "more than 50 recipients")

# Wording check: filler, dashes, emoji, markup; whole words; --allow takes the whole word.
bad = copy.deepcopy(spec)
bad["intro"] = ["I hope this email finds you well — we're excited to leverage it ⏰", "See [here](javascript:x)"]
for needle in ("finds you", "dash used", "excited", "'leverage'", "emoji", "unfinished markup"):
    fails(bad, needle)
w = copy.deepcopy(spec)
w["intro"] = ["You need elevated rights within today's window; reach outside the VPN. Print in landscape mode."]
assert m.check(w) == ["intro[0]: 'elevated' reads as filler -> say what improves"], m.check(w)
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
reply = spec["reply_to"][0]
for needle in (f'src="cid:{m.LOGO_CID}"', "<v:rect", 'href="https://aka.ms/mfasetup"', "Action needed · by Friday, Dec 12",
               f"mailto:{reply}?subject=Done%3A%20Authenticator%20set%20up", f"Replies go to {reply}", m.RED):
    assert needle in page, needle
assert "mailto:o%27brien@calibercompletions.com?" in m.build_html({**spec, "reply_to": ["o'brien@calibercompletions.com"]}, "x")

# MIME: From is the SES sender with a display name, Reply-To set, bcc only on the envelope,
# a text part and an HTML part, the logo inline by Content-ID, each address once.
full = {**spec, "cc": ["c@example.com"], "bcc": ["b@example.com", "YOU@example.com"], "importance": "high"}
data, rcpts = m.build_mime(full)
msg = email.message_from_bytes(data, policy=email.policy.default)
assert msg["From"] == "Caliber IT <no-reply@calibercompletions.com>" and msg["Reply-To"] == reply
assert msg["To"] == "you@example.com" and msg["Cc"] == "c@example.com" and msg["Bcc"] is None
assert rcpts == ["you@example.com", "c@example.com", "b@example.com"] and msg["Importance"] == "High"
assert b"\r\n" in data and b"Content-Transfer-Encoding: quoted-printable" in data
text = msg.get_body(("plain",)).get_content()
assert text.startswith("Set up Microsoft Authenticator") and "**" not in text
assert "1. On your phone, install Microsoft Authenticator" in text and "Start setup: https://aka.ms/mfasetup" in text
assert f"When you finish, email {reply} with the subject: Done: Authenticator set up" in text
assert f"cid:{m.LOGO_CID}" in msg.get_body(("html",)).get_content()
logo = next(p for p in msg.walk() if p.get_content_type() == "image/png")
assert logo["Content-ID"] == f"<{m.LOGO_CID}>" and logo.get_content() == m.LOGO.read_bytes()
data, rcpts = m.build_mime(full, test_to="me@calibercompletions.com")
msg = email.message_from_bytes(data, policy=email.policy.default)
assert rcpts == ["me@calibercompletions.com"] and msg["Subject"].startswith("[TEST] ") and msg["Cc"] is None
data, rcpts = m.build_mime({**spec, "to": [], "bcc": ["b@example.com"]})
assert email.message_from_bytes(data)["To"] == "undisclosed-recipients:;" and rcpts == ["b@example.com"]

# The relay, run in-process against a fake smtplib: SENT, FAILED before anything went out,
# UNKNOWN when the connection drops mid-send, OK for the login check. It never prints a setting.
tmp = tempfile.TemporaryDirectory()
env = Path(tmp.name) / "smtp.env"
SETTINGS = ("export PULSE_CLOUD_PORTAL_SMTP_HOST=smtp.example\nPULSE_CLOUD_PORTAL_SMTP_PORT=587\n"
            "PULSE_CLOUD_PORTAL_SMTP_USERNAME=user\nPULSE_CLOUD_PORTAL_SMTP_PASSWORD='p4ss'\n"
            "PULSE_CLOUD_PORTAL_MAIL_FROM=no-reply@calibercompletions.com\n")


def relay(data, fail_at=None, sends_as=None, rcpts=("a@calibercompletions.com",), size=None):
    env.write_text(SETTINGS.replace("no-reply@", sends_as or "no-reply@"))

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            pass

        def starttls(self, context):
            pass

        def login(self, user, pw):
            assert (user, pw) == ("user", "p4ss")
            if fail_at == "login":
                raise smtplib.SMTPAuthenticationError(535, b"Authentication Credentials Invalid")

        def sendmail(self, sender, rcpts, data):
            errors = {"drop": smtplib.SMTPServerDisconnected("Connection unexpectedly closed"),
                      "rcpt": smtplib.SMTPRecipientsRefused({r: (550, b"no") for r in rcpts}),
                      "garbled": smtplib.SMTPDataError(-1, b"unreadable reply"),
                      "rejected": smtplib.SMTPDataError(554, b"Message rejected")}
            if fail_at in errors:
                raise errors[fail_at]
            return {}

        def quit(self):
            pass

    fake = types.ModuleType("smtplib")
    fake.__dict__.update({k: getattr(smtplib, k) for k in dir(smtplib) if k.startswith("SMTP")})
    fake.SMTP = FakeSMTP
    real, sys.modules["smtplib"] = sys.modules["smtplib"], fake
    argv, stdin, out = sys.argv, sys.stdin, io.StringIO()
    sys.argv = ["-c", str(env), str(len(data) if size is None else size), *rcpts]
    sys.stdin = io.TextIOWrapper(io.BytesIO(data))
    try:
        with contextlib.redirect_stdout(out):
            exec(m.RELAY, {"__name__": "__main__"})
    except SystemExit:
        pass
    finally:
        sys.modules["smtplib"], sys.argv, sys.stdin = real, argv, stdin
    assert "p4ss" not in out.getvalue() and "user" not in out.getvalue().replace("unusable", "")
    return out.getvalue().strip()


data, _ = m.build_mime(spec)
assert relay(data) == "SENT refused=", relay(data)
assert relay(b"", rcpts=()) == "OK login as no-reply@calibercompletions.com"  # check: log in, send nothing
assert relay(data[:2000], size=len(data)).startswith("FAILED the message arrived cut off (2000 of")
assert relay(data, "login").startswith("FAILED login: (535")
assert relay(data, "rcpt").startswith("FAILED send:")
assert relay(data, "rejected").startswith("FAILED send: (554")
assert relay(data, "garbled").startswith("UNKNOWN send:")
assert relay(data, "drop").startswith("UNKNOWN send: Connection unexpectedly closed")
assert relay(data, sends_as="other@").startswith("FAILED the SMTP account sends as other@calibercompletions.com")
tmp.cleanup()

# send(): how each relay or ssh outcome is reported. Nothing is run for real.
m.relay_cmd = lambda rcpts, size: ["ssh", "UBNT01", "python3 -c ..."]


def answer(rc, out=b"", err=b""):
    m.subprocess.run = lambda *a, **k: subprocess.CompletedProcess(a, rc, out, err)


def raises(exc):
    def run(*a, **k):
        raise exc
    m.subprocess.run = run


answer(0, b"SENT refused=\n")
out = io.StringIO()
with contextlib.redirect_stdout(out):
    m.send(spec, None)
assert out.getvalue().startswith("SENT from Caliber IT <no-reply@calibercompletions.com> to you@example.com"), out.getvalue()
answer(0, b"SENT refused=x@calibercompletions.com\n")
out = io.StringIO()
with contextlib.redirect_stdout(out):
    m.send(spec, None)
assert "only they did not get it" in out.getvalue()
for args, needle, code in [
    ((0, b"FAILED login: (535, b'Authentication Credentials Invalid')\n"), "Nothing was sent", 1),
    ((0, b"UNKNOWN send: Connection unexpectedly closed\n"), "OUTCOME UNKNOWN", 2),
    ((255, b"", b"ssh: connect to host ubnt01 port 22: Connection timed out\n"), "Nothing was sent", 1),
    ((255, b"", b"Host key verification failed.\n"), "Nothing was sent", 1),
    ((255, b"", b"client_loop: send disconnect: Connection timed out\n"), "OUTCOME UNKNOWN", 2),
    ((255, b"", b"Connection to ubnt01 closed by remote host.\n"), "OUTCOME UNKNOWN", 2),
]:
    answer(*args)
    exits(lambda: m.send(spec, None), needle, code)
raises(subprocess.TimeoutExpired("ssh", 100))
exits(lambda: m.send(spec, None), "OUTCOME UNKNOWN", code=2)
raises(FileNotFoundError("ssh"))
exits(lambda: m.send(spec, None), "Nothing was sent")
answer(0, b"OK login as no-reply@calibercompletions.com\n")
with contextlib.redirect_stdout(io.StringIO()) as out:
    m.check_login()
assert out.getvalue().startswith("SMTP OK login as no-reply@calibercompletions.com on UBNT01 over ssh")
raises(subprocess.TimeoutExpired("ssh", 60))
exits(m.check_login, "no answer from UBNT01")

print("selftest OK")
