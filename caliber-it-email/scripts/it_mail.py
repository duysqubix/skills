#!/usr/bin/env python3
"""Build and send Caliber-branded IT emails from no-reply@calibercompletions.com (Amazon SES SMTP).

  it_mail.py build SPEC.json [--out DIR] [--render]   preview HTML (and PNGs) plus the wording check
  it_mail.py send  SPEC.json --test ADDRESS          one copy to ADDRESS only, subject marked [TEST]
  it_mail.py send  SPEC.json --yes                   the real send to the spec's recipients
  it_mail.py check                                   log in to the SMTP account, send nothing
  (send with neither flag prints what it would send and stops)

The message is built here; the SES SMTP account in ~/.config/pulse-ops-standup/smtp.env sends it.
Off that host the script pipes the message to it over `ssh UBNT01`, so the password never leaves it.
Stdlib only. Spec format: ../assets/example.json.
"""
import argparse, base64, email.policy, email.utils, html, json, re, shlex, subprocess, sys, urllib.parse
from email.message import EmailMessage
from pathlib import Path

SENDER, SENDER_NAME = "no-reply@calibercompletions.com", "Caliber IT"
DOMAIN = "calibercompletions.com"
MAIL_HOST = "UBNT01"  # ssh alias of the machine holding the SMTP settings
SMTP_ENV = "~/.config/pulse-ops-standup/smtp.env"
MAX_RECIPIENTS = 50  # Amazon SES limit per message
LOGO = Path(__file__).resolve().parent.parent / "assets" / "caliber-header.png"
LOGO_CID = "caliber-logo@calibercompletions.com"
MAX_LABEL = 30  # button text; Outlook draws buttons at a fixed size

# Caliber email look, taken from the Pulse portal emails: dark header, red rule, Proxima Nova/Calibri.
FONT = "'Proxima Nova',Calibri,-apple-system,'Segoe UI',Roboto,Helvetica,Arial,sans-serif"
MONO = "'JetBrains Mono',ui-monospace,Menlo,Consolas,monospace"
RED, DARK, INK, MUTED, LINE, PAGE, LINK, CHROME = (
    "#CD343A", "#161616", "#1B2229", "#565C63", "#DFE2E6", "#F3F4F6", "#1D63A3", "#B7BABB")

TOP_KEYS = {"to", "cc", "bcc", "reply_to", "importance", "subject", "preheader", "label", "eyebrow",
            "title", "intro", "action", "sections", "closing", "signoff"}
ACTION_KEYS = {"title", "deadline", "time", "steps", "button", "confirm"}
BLOCK_KEYS = {"p": {"text"}, "bullets": {"items"}, "steps": {"items"}, "details": {"rows"},
              "note": {"text"}, "button": {"label", "url"}}
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
LINK_RE = re.compile(r"\[([^\]]+)\]\(((?:https://|mailto:|tel:)[^\s()<>\"]+)\)")
BOLD_RE = re.compile(r"\*\*(.+?)\*\*")

# Wording check: the AI tells prose-anti-slop names, plus stock email filler. Case-blind, whole words;
# a trailing * marks a stem that matches any ending ("leverag*" = leverage, leveraging).
SLOP = [(re.compile(r"\b(?:" + (pat[:-1] + r")\w*" if pat.endswith("*") else pat + r")\b"), re.I), fix)
        for pat, fix in [
    (r"hope (this|the) (email|message|note)? ?finds you", "open with the point"),
    (r"(don'?t|do not) hesitate", "say who to contact and how"),
    (r"feel free to", "say what they can do"), (r"reach out", "say reply, call or email"),
    (r"rest assured", "state the fact"),
    (r"(we('re| are)|i('m| am)) (so )?(excited|thrilled|delighted|pleased) to", "state the change"),
    (r"delv*", "look at"), (r"seamless*", "say what works"), (r"leverag*", "use"), (r"utiliz*", "use"),
    (r"robust", "name the property"), (r"cutting[- ]edge", "name it"), (r"state[- ]of[- ]the[- ]art", "name it"),
    (r"game[- ]changer*", "say what changes"), (r"elevat*", "say what improves"),
    (r"streamlin*", "say what gets shorter"), (r"empower*", "say what they can now do"),
    (r"harness(ing)?", "use"), (r"journey*", "name the steps"),
    (r"landscape\b(?! (mode|orientation|page))", "situation"),
    (r"navigat(e|ing) (the|these|this|our)", "handle, or 'go to'"), (r"unpack*", "explain"),
    (r"lean into", "accept"), (r"double down", "commit"), (r"deep dive", "look"), (r"dive into", "start with"),
    (r"take a step back", "reconsider"), (r"(moving|going) forward", "give the date"),
    (r"circle back", "follow up on <date>"), (r"touch base", "talk"), (r"on the same page", "agreed"),
    (r"synerg*", "cut it"), (r"(best|world)[- ]class", "cut it"), (r"in today'?s", "cut it"),
    (r"(it'?s|it is) (worth noting|important to note)", "state it"), (r"please note( that)?", "state it"),
    (r"at the end of the day", "cut it"), (r"at its core", "cut it"), (r"kindly", "please"),
    (r"at your earliest convenience", "give a date"), (r"furthermore", "cut it"), (r"moreover", "cut it"),
    (r"additionally", "also"), (r"in order to", "to"), (r"a testament to", "cut it"),
    (r"here'?s (the thing|what|why|how|this|that)", "state it"), (r"let that sink in", "cut it"),
    (r"make no mistake", "cut it"), (r"full stop", "cut it"),
    (r"thank you for your (patience|understanding)", "say what changed for them"),
    (r"(apologi[sz]e|sorry) for any inconvenience", "name the disruption"),
    (r"(revolutioniz|transformativ|pivotal|crucial|comprehensive)*", "say the concrete thing"),
    (r"(really|just|literally|genuinely|honestly|simply|actually|deeply|truly|fundamentally|inherently|"
     r"inevitably|interestingly|importantly)", "cut the adverb"),
]]
EMOJI_RE = re.compile("[⌀-⏿☀-➿⭐⭕️\U0001F000-\U0001FAFF]")


def die(msg, code=1):
    print(f"it_mail: {msg}", file=sys.stderr)
    sys.exit(code)


def valid_email(a):
    return isinstance(a, str) and EMAIL_RE.fullmatch(a) is not None and ".." not in a and not a.startswith(".")


def str_list(v):
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


# ---------- spec checks ----------
def texts(spec):
    """(where, text, plain) for every piece of wording a reader sees. plain = shown without markup."""
    out = [(k, spec[k], k in ("subject", "preheader")) for k in ("subject", "preheader", "label", "eyebrow", "title")
           if spec.get(k)]
    for k in ("intro", "closing", "signoff"):
        out += [(f"{k}[{i}]", t, False) for i, t in enumerate(spec.get(k) or [])]
    a = spec.get("action") or {}
    out += [(f"action.{k}", a[k], False) for k in ("title", "deadline", "time") if a.get(k)]
    out += [(f"action.steps[{i}]", t, False) for i, t in enumerate(a.get("steps") or [])]
    if a.get("button"):
        out.append(("action.button.label", a["button"]["label"], True))
    c = a.get("confirm") or {}
    out += [(f"action.confirm.{k}", c[k], k != "note") for k in ("label", "subject", "note") if c.get(k)]
    for i, sec in enumerate(spec.get("sections") or []):
        out.append((f"sections[{i}].title", sec["title"], False))
        for j, b in enumerate(sec.get("blocks") or []):
            w = f"sections[{i}].blocks[{j}]"
            if b.get("text"):
                out.append((f"{w}.text", b["text"], False))
            if b.get("label"):
                out.append((f"{w}.label", b["label"], True))
            out += [(f"{w}.items[{n}]", t, False) for n, t in enumerate(b.get("items") or [])]
            out += [(f"{w}.rows[{n}]", " ".join(r), False) for n, r in enumerate(b.get("rows") or [])]
    return out


def check(spec, sending=False, allow=(), external=False):
    """Return a list of problems. Empty = good to build or send."""
    if not isinstance(spec, dict):
        return ["the spec must be a JSON object"]
    errs = []
    add = errs.append

    def text(d, k, where, required=False):
        v = d.get(k)
        if v is None and not required:
            return
        if not isinstance(v, str) or not v.strip():
            add(f"'{where}' must be text" + (" (required)" if required else ""))

    def keys(d, allowed, where):
        errs.extend(f"{where}: unknown key '{k}' (typo?)" for k in d.keys() - allowed)

    def button(d, where, schemes=("https://", "mailto:")):
        if not isinstance(d, dict):
            return add(f"{where} must be an object with 'label' and 'url'")
        keys(d, {"label", "url"}, where)
        text(d, "label", f"{where}.label", True)
        text(d, "url", f"{where}.url", True)
        if isinstance(d.get("url"), str) and not d["url"].startswith(schemes):
            add(f"{where}.url must start with {' or '.join(schemes)}")

    keys(spec, TOP_KEYS, "spec")
    for k in ("subject", "title"):
        text(spec, k, k, True)
    for k in ("preheader", "label", "eyebrow"):
        text(spec, k, k)
    for k in ("intro", "closing", "signoff"):
        if k in spec and not str_list(spec[k]):
            add(f"'{k}' must be a list of text")
    addrs = {}
    for k in ("to", "cc", "bcc", "reply_to"):
        v = spec.get(k, [])
        if not (isinstance(v, list) and all(valid_email(x) for x in v)):
            add(f"'{k}' must be a list of email addresses")
            v = []
        addrs[k] = v
    if sending and not (addrs["to"] or addrs["cc"] or addrs["bcc"]):
        add("no recipients: set 'to', 'cc' or 'bcc'")
    if not addrs["reply_to"]:
        add("'reply_to' is required: the sender is no-reply@, so replies need a person or team (usually the requester)")
    if len(addrs["to"]) + len(addrs["cc"]) > 10:
        add("more than 10 addresses in to/cc: send to a group address or put people in bcc")
    if len(addrs["to"]) + len(addrs["cc"]) + len(addrs["bcc"]) > MAX_RECIPIENTS:
        add(f"more than {MAX_RECIPIENTS} recipients: Amazon SES takes {MAX_RECIPIENTS} per message, use a group address")
    if sending and not external:
        outside = [x for v in addrs.values() for x in v if not x.lower().endswith("@" + DOMAIN)]
        if outside:
            add(f"outside @{DOMAIN}: {', '.join(outside)}. Pass --external only if the user asked for that")
    if spec.get("importance", "normal") not in ("low", "normal", "high"):
        add("'importance' must be low, normal or high")

    a = spec.get("action")
    if a is not None:
        if not isinstance(a, dict):
            add("'action' must be an object")
        else:
            keys(a, ACTION_KEYS, "action")
            for k in ("title", "deadline", "time"):
                text(a, k, f"action.{k}")
            if "steps" in a and not str_list(a["steps"]):
                add("'action.steps' must be a list of text")
            if not (a.get("steps") or a.get("button")):
                add("action needs 'steps' or a 'button' (what exactly should they do?)")
            if "button" in a:
                button(a["button"], "action.button")
            c = a.get("confirm")
            if c is not None:
                if not isinstance(c, dict):
                    add("'action.confirm' must be an object")
                else:
                    keys(c, {"label", "subject", "note"}, "action.confirm")
                    text(c, "label", "action.confirm.label", True)
                    text(c, "subject", "action.confirm.subject", True)
                    text(c, "note", "action.confirm.note")

    secs = spec.get("sections", [])
    if not isinstance(secs, list):
        add("'sections' must be a list")
        secs = []
    for i, sec in enumerate(secs):
        w = f"sections[{i}]"
        if not isinstance(sec, dict) or not isinstance(sec.get("blocks", []), list):
            add(f"{w} must be an object with 'title' and a list of 'blocks'")
            continue
        keys(sec, {"title", "blocks"}, w)
        text(sec, "title", f"{w}.title", True)
        for j, b in enumerate(sec.get("blocks", [])):
            wb = f"{w}.blocks[{j}]"
            kind = b.get("type") if isinstance(b, dict) else None
            if not isinstance(kind, str) or kind not in BLOCK_KEYS:
                add(f"{wb}: 'type' must be one of {', '.join(BLOCK_KEYS)}")
                continue
            keys(b, BLOCK_KEYS[kind] | {"type"}, wb)
            if kind in ("p", "note"):
                text(b, "text", f"{wb}.text", True)
            elif kind in ("bullets", "steps"):
                if not (str_list(b.get("items")) and b["items"]):
                    add(f"{wb}.items must be a list of text")
            elif kind == "details":
                rows = b.get("rows")
                if not (isinstance(rows, list) and rows and all(str_list(r) and len(r) == 2 for r in rows)):
                    add(f"{wb}.rows must be a list of [label, value] pairs")
            else:
                button(b, wb)
    if errs:
        return errs  # the wording check needs a well-formed spec

    allow = {x.lower() for x in allow}
    for where, t, plain in texts(spec):
        for pat, fix in SLOP:
            for m in pat.finditer(t):
                word = m.group(0)  # the whole word, so --allow takes "elevated", not the stem
                if word.lower() not in allow:
                    add(f"{where}: '{word}' reads as filler -> {fix}")
        if "—" in t or " – " in t or " -- " in t:
            add(f"{where}: dash used as a pause -> use a period, comma or colon")
        if EMOJI_RE.search(t):
            add(f"{where}: emoji -> remove it")
        if plain and ("**" in t or "](" in t):
            add(f"{where}: shown as plain text, so no **bold** or [links] here")
        rest = BOLD_RE.sub("", LINK_RE.sub("", t))
        if not plain and ("**" in rest or "](" in rest):
            add(f"{where}: unfinished markup. Use **bold** and [label](https://...); "
                "a URL with brackets or spaces needs them encoded (%28 %29 %20)")
    for where, t, plain in texts(spec):
        if where.endswith(".label") and plain and len(t) > MAX_LABEL:
            add(f"{where}: button text over {MAX_LABEL} characters")
    if len(spec["subject"]) > 78:
        add("subject is over 78 characters: phones cut it off")
    return errs


# ---------- HTML ----------
def bold(escaped):
    return BOLD_RE.sub(r"<strong>\1</strong>", escaped)


def fmt(text):
    """Escape, then [label](url) with safe schemes, then **bold**. Links go first so a URL is never bolded."""
    links = []

    def stash(m):
        links.append(f'<a href="{html.escape(m.group(2))}" style="color:{LINK};text-decoration:underline;">'
                     + bold(html.escape(m.group(1))) + "</a>")
        return f"\x00{len(links) - 1}\x00"

    out = bold(html.escape(LINK_RE.sub(stash, text.replace("\x00", ""))))
    return re.sub("\x00(\\d+)\x00", lambda m: links[int(m.group(1))], out)


def gap(px):
    """Vertical space Outlook's Word engine respects (it ignores div margins and padding)."""
    return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr><td height="{px}" '
            f'style="height:{px}px;font-size:{px}px;line-height:{px}px;mso-line-height-rule:exactly;">&nbsp;</td>'
            f'</tr></table>')


def p(text, size=16, color=INK, mb=14, extra=""):
    return f'<p style="margin:0 0 {mb}px;font-size:{size}px;line-height:1.55;color:{color};{extra}">{fmt(text)}</p>'


def label(text, color=MUTED, mb=10):
    return (f'<p style="margin:0 0 {mb}px;font-size:11px;line-height:1.3;font-weight:700;letter-spacing:0.14em;'
            f'text-transform:uppercase;color:{color};">{fmt(text)}</p>')


def button(text, url, primary=True):
    """Bulletproof button: VML for Outlook desktop, a styled link everywhere else."""
    bg, fg, edge = (RED, "#FFFFFF", RED) if primary else ("#FFFFFF", INK, INK)
    w, href, t = max(160, min(470, 10 * len(text) + 64)), html.escape(url), html.escape(text)
    return (f'<table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr>'
            f'<td align="center" bgcolor="{bg}" style="background:{bg};border-radius:2px;">'
            f'<!--[if mso]><v:rect xmlns:v="urn:schemas-microsoft-com:vml" href="{href}" style="height:46px;'
            f'v-text-anchor:middle;width:{w}px;" strokecolor="{edge}" strokeweight="2px" fillcolor="{bg}">'
            f'<center style="color:{fg};font-family:Arial,sans-serif;font-size:16px;font-weight:bold;">{t}</center>'
            f'</v:rect><![endif]--><!--[if !mso]><!--><a href="{href}" style="display:inline-block;padding:12px 30px;'
            f'border:2px solid {edge};border-radius:2px;background:{bg};font-family:{FONT};font-size:16px;'
            f'line-height:20px;font-weight:700;color:{fg};text-decoration:none;">{t}</a><!--<![endif]-->'
            f'</td></tr></table>')


def steps(items):
    rows = "".join(
        f'<tr><td width="34" valign="top" style="padding:0 0 12px;"><table role="presentation" cellpadding="0" '
        f'cellspacing="0" border="0"><tr><td width="24" height="24" align="center" style="width:24px;height:24px;'
        f'background:{DARK};border-radius:12px;color:#FFFFFF;font-size:12px;line-height:24px;font-weight:700;'
        f'font-family:{FONT};">{n}</td></tr></table></td><td valign="top" style="padding:2px 0 12px;font-size:15px;'
        f'line-height:1.5;color:{INK};font-family:{FONT};">{fmt(t)}</td></tr>'
        for n, t in enumerate(items, 1))
    return f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">{rows}</table>'


def block(b):
    kind = b["type"]
    if kind == "p":
        return p(b["text"])
    if kind == "bullets":
        lis = "".join(f'<li style="margin:0 0 8px;font-size:16px;line-height:1.55;color:{INK};">{fmt(t)}</li>'
                      for t in b["items"])
        return f'<ul style="margin:0 0 14px;padding:0 0 0 22px;">{lis}</ul>'
    if kind == "steps":
        return steps(b["items"]) + gap(6)
    if kind == "details":
        rows = "".join(
            f'<tr><td valign="top" width="38%" style="padding:9px 12px 9px 0;border-bottom:1px solid {LINE};'
            f'font-size:14px;line-height:1.45;color:{MUTED};font-family:{FONT};">{fmt(k)}</td>'
            f'<td valign="top" style="padding:9px 0;border-bottom:1px solid {LINE};font-size:15px;line-height:1.45;'
            f'font-weight:600;color:{INK};font-family:{FONT};">{fmt(v)}</td></tr>' for k, v in b["rows"])
        return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
                f'style="border-top:1px solid {LINE};">{rows}</table>' + gap(16))
    if kind == "note":
        return (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
                f'style="background:{PAGE};border:1px solid {LINE};border-left:4px solid {DARK};">'
                f'<tr><td style="padding:14px 16px;font-size:14px;line-height:1.55;color:{INK};font-family:{FONT};">'
                f'{fmt(b["text"])}</td></tr></table>' + gap(16))
    return gap(4) + button(b["label"], b["url"], primary=False) + gap(16)


def action_card(a, reply_addr):
    top = "Action needed" + (f" · by {a['deadline']}" if a.get("deadline") else "")
    parts = [label(top, RED, 6),
             f'<p style="margin:0 0 {4 if a.get("time") else 16}px;font-size:19px;line-height:1.3;font-weight:700;'
             f'color:{INK};">{fmt(a.get("title") or "What you need to do")}</p>']
    if a.get("time"):
        parts.append(p(a["time"], 14, MUTED, 16))
    if a.get("steps"):
        parts.append(steps(a["steps"]))
    if a.get("button"):
        b = a["button"]
        parts += [gap(8), button(b["label"], b["url"])]
        if b["url"].startswith("https://"):
            parts.append(p("Button not working? Copy this link into your browser:", 13, MUTED, 0, "margin-top:12px;")
                         + f'<p style="margin:2px 0 0;"><a href="{html.escape(b["url"])}" style="font-family:{MONO};'
                           f'font-size:12.5px;color:{LINK};word-break:break-all;">{html.escape(b["url"])}</a></p>')
    c = a.get("confirm")
    if c:
        mailto = f"mailto:{urllib.parse.quote(reply_addr, safe='@')}?subject={urllib.parse.quote(c['subject'])}"
        parts.append(gap(22) + f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">'
                     f'<tr><td style="padding-top:18px;border-top:1px solid {LINE};font-family:{FONT};">'
                     + p(c.get("note") or "When you finish, press this button and send the email it opens.", 14, MUTED, 10)
                     + button(c["label"], mailto, primary=False) + '</td></tr></table>')
    return (f'<tr><td class="px" style="padding:26px 40px 0;font-family:{FONT};"><table role="presentation" '
            f'width="100%" cellpadding="0" cellspacing="0" border="0" style="border:1px solid {LINE};'
            f'border-top:4px solid {RED};"><tr><td style="padding:20px 22px 22px;font-family:{FONT};">'
            f'{"".join(parts)}</td></tr></table></td></tr>')


def build_html(spec, logo_src):
    s = spec
    reply_addr = s["reply_to"][0]
    pre = (f'<div style="display:none;max-height:0;overflow:hidden;mso-hide:all;font-size:1px;line-height:1px;'
           f'color:{PAGE};">{html.escape(s["preheader"])}' + "&#8199;&#847;" * 40 + '</div>') if s.get("preheader") else ""
    intro = "".join(p(t) for t in s.get("intro") or [])
    sections = "".join(
        f'<tr><td class="px" style="padding:30px 40px 0;font-family:{FONT};color:{INK};">'
        f'<p style="margin:0 0 14px;padding-top:24px;border-top:1px solid {LINE};font-size:11px;line-height:1.3;'
        f'font-weight:700;letter-spacing:0.14em;text-transform:uppercase;color:{MUTED};">{fmt(sec["title"])}</p>'
        f'{"".join(block(b) for b in sec.get("blocks") or [])}</td></tr>' for sec in s.get("sections") or [])
    closing = "".join(p(t, 15) for t in s.get("closing") or [])
    signoff = s.get("signoff") or ["Thanks,", "Caliber IT"]
    last = len(signoff) - 1
    sign = "".join(p(t, 15, mb=0 if i == last else 2, extra="font-weight:700;" if i == last else "")
                   for i, t in enumerate(signoff))
    eyebrow = label(s["eyebrow"], MUTED, 8) if s.get("eyebrow") else ""
    action = action_card(s["action"], reply_addr) if s.get("action") else ""
    return f'''<!doctype html>
<html lang="en" xmlns="http://www.w3.org/1999/xhtml" xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="x-apple-disable-message-reformatting"><meta name="color-scheme" content="light"><meta name="supported-color-schemes" content="light">
<title>{html.escape(s["subject"])}</title>
<!--[if mso]><noscript><xml><o:OfficeDocumentSettings><o:PixelsPerInch>96</o:PixelsPerInch></o:OfficeDocumentSettings></xml></noscript><![endif]-->
<style>
  body {{ margin:0; padding:0; width:100% !important; -webkit-text-size-adjust:100%; -ms-text-size-adjust:100%; }}
  img {{ border:0; outline:none; text-decoration:none; -ms-interpolation-mode:bicubic; }}
  a {{ color:{LINK}; }}
  @media (max-width:620px) {{
    .px {{ padding-left:22px !important; padding-right:22px !important; }}
    .h1 {{ font-size:24px !important; }}
    .hdr-label {{ display:none !important; }}
  }}
</style></head>
<body style="margin:0;padding:0;background:{PAGE};">{pre}
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="background:{PAGE};"><tr><td align="center" style="padding:24px 10px 32px;">
<!--[if mso]><table role="presentation" width="600" cellpadding="0" cellspacing="0" border="0"><tr><td><![endif]-->
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:600px;background:#FFFFFF;border:1px solid {LINE};">
  <tr><td class="px" style="background:{DARK};padding:20px 40px;border-bottom:4px solid {RED};">
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0"><tr>
      <td valign="middle"><img src="{logo_src}" width="152" height="48" alt="Caliber Completion Services" style="display:block;width:152px;height:48px;color:#FFFFFF;font-family:Arial,sans-serif;font-size:16px;font-weight:700;"></td>
      <td class="hdr-label" valign="middle" align="right" style="font-family:{FONT};font-size:11px;line-height:1.3;font-weight:700;letter-spacing:0.14em;text-transform:uppercase;color:{CHROME};">{fmt(s.get("label") or "IT Team")}</td>
    </tr></table></td></tr>
  <tr><td class="px" style="padding:34px 40px 0;font-family:{FONT};color:{INK};">{eyebrow}
    <h1 class="h1" style="margin:0;font-size:28px;line-height:1.15;font-weight:600;letter-spacing:-0.01em;color:{INK};">{fmt(s["title"])}</h1>
    {gap(16)}<table role="presentation" cellpadding="0" cellspacing="0" border="0"><tr><td width="120" height="4" style="width:120px;height:4px;background:{RED};font-size:4px;line-height:4px;mso-line-height-rule:exactly;">&nbsp;</td></tr></table>{gap(24)}
    {intro}</td></tr>
  {action}
  {sections}
  <tr><td class="px" style="padding:30px 40px 34px;font-family:{FONT};">{closing}{sign}</td></tr>
</table>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width:600px;">
  <tr><td class="px" style="padding:18px 40px 0;font-family:{FONT};font-size:12px;line-height:1.6;color:{MUTED};">
    Sent by the Caliber IT team. Replies go to {html.escape(reply_addr)}.<br>Caliber Completion Services</td></tr>
</table>
<!--[if mso]></td></tr></table><![endif]-->
</td></tr></table>
</body></html>'''


# ---------- SMTP ----------
def plain(t):
    """Body markup as plain text: links become "label (address)", bold loses its stars."""
    t = LINK_RE.sub(lambda m: f"{m.group(1)} ({m.group(2).removeprefix('mailto:').removeprefix('tel:')})", t)
    return BOLD_RE.sub(r"\1", t)


def build_text(spec):
    """The plain-text part, for clients and previews that skip HTML."""
    s, a = spec, spec.get("action") or {}
    out = [plain(s["title"]), ""] + [plain(t) + "\n" for t in s.get("intro") or []]
    if a:
        out.append("ACTION NEEDED" + (f", by {plain(a['deadline'])}" if a.get("deadline") else "")
                   + f": {plain(a.get('title') or 'What you need to do')}")
        if a.get("time"):
            out.append(plain(a["time"]))
        out += [f"{n}. {plain(t)}" for n, t in enumerate(a.get("steps") or [], 1)]
        if a.get("button"):
            out.append(f"{a['button']['label']}: {a['button']['url'].removeprefix('mailto:')}")
        if a.get("confirm"):
            out.append(f"When you finish, email {s['reply_to'][0]} with the subject: {a['confirm']['subject']}")
        out.append("")
    for sec in s.get("sections") or []:
        out.append(plain(sec["title"]).upper())
        for b in sec.get("blocks") or []:
            kind = b["type"]
            if kind in ("p", "note"):
                out.append(plain(b["text"]))
            elif kind == "bullets":
                out += [f"- {plain(t)}" for t in b["items"]]
            elif kind == "steps":
                out += [f"{n}. {plain(t)}" for n, t in enumerate(b["items"], 1)]
            elif kind == "details":
                out += [f"{plain(k)}: {plain(v)}" for k, v in b["rows"]]
            else:
                out.append(f"{b['label']}: {b['url'].removeprefix('mailto:')}")
        out.append("")
    out += [plain(t) + "\n" for t in s.get("closing") or []]
    out += [plain(t) for t in s.get("signoff") or ["Thanks,", "Caliber IT"]]
    return "\n".join(out) + f"\n\n--\nSent by the Caliber IT team. Replies go to {s['reply_to'][0]}.\n"


def build_mime(spec, test_to=None):
    """(message bytes, envelope recipients). A test goes to test_to only, subject marked, no cc or bcc."""
    to = [test_to] if test_to else spec.get("to", [])
    cc, bcc = ([], []) if test_to else (spec.get("cc", []), spec.get("bcc", []))
    msg = EmailMessage()
    msg["Subject"] = ("[TEST] " if test_to else "") + " ".join(spec["subject"].split())
    msg["From"] = email.utils.formataddr((SENDER_NAME, SENDER))
    msg["To"] = ", ".join(to) if to or cc else "undisclosed-recipients:;"
    if cc:
        msg["Cc"] = ", ".join(cc)
    msg["Reply-To"] = ", ".join(spec["reply_to"])
    msg["Date"] = email.utils.formatdate(localtime=True)
    msg["Message-ID"] = email.utils.make_msgid(domain=DOMAIN)
    if spec.get("importance", "normal") != "normal":
        msg["Importance"] = spec["importance"].capitalize()
        msg["X-Priority"] = "1" if spec["importance"] == "high" else "5"
    msg.set_content(build_text(spec), cte="quoted-printable")
    msg.add_alternative(build_html(spec, f"cid:{LOGO_CID}"), subtype="html", cte="quoted-printable")
    msg.get_payload()[1].add_related(LOGO.read_bytes(), "image", "png", cid=f"<{LOGO_CID}>",
                                     filename=LOGO.name, disposition="inline")
    seen, rcpts = set(), []
    for a in to + cc + bcc:  # each address once, whatever its case
        if a.lower() not in seen:
            seen.add(a.lower())
            rcpts.append(a)
    return msg.as_bytes(policy=email.policy.SMTP), rcpts


# Runs where the SMTP settings live: argv = settings path, message size, recipients; stdin = the message.
# Prints one line: SENT, FAILED (nothing went out), UNKNOWN (cut off mid-send) or OK (login check).
# Never prints a setting.
RELAY = r'''
import email, email.utils, os, smtplib, ssl, sys
path, size, rcpts = os.path.expanduser(sys.argv[1]), int(sys.argv[2]), sys.argv[3:]
try:
    vals = {}
    for line in open(path):
        line = line.strip()
        line = line[7:] if line.startswith("export ") else line
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            vals[k.strip()] = v.strip().strip("\"'")
    p = "PULSE_CLOUD_PORTAL_"
    host, port = vals[p + "SMTP_HOST"], int(vals[p + "SMTP_PORT"])
    user, pw = vals[p + "SMTP_USERNAME"], vals[p + "SMTP_PASSWORD"]
    sender = email.utils.parseaddr(vals[p + "MAIL_FROM"])[1]
except Exception as e:
    print("FAILED no usable SMTP settings in %s (%s)" % (path, type(e).__name__))
    sys.exit(0)
msg = sys.stdin.buffer.read()
if len(msg) != size:
    print("FAILED the message arrived cut off (%d of %d bytes)" % (len(msg), size))
    sys.exit(0)
if rcpts and email.utils.parseaddr(email.message_from_bytes(msg)["From"] or "")[1].lower() != sender.lower():
    print("FAILED the SMTP account sends as %s, not the message's From" % sender)
    sys.exit(0)
stage = "connect"
try:
    s = smtplib.SMTP_SSL(host, port, timeout=30) if port == 465 else smtplib.SMTP(host, port, timeout=30)
    if port != 465:
        s.starttls(context=ssl.create_default_context())
    stage = "login"
    s.login(user, pw)
    if not rcpts:  # login check only
        s.quit()
        print("OK login as %s" % sender)
        sys.exit(0)
    stage = "send"
    refused = s.sendmail(sender, rcpts, msg)
except smtplib.SMTPDataError as e:  # a real 4xx/5xx = refused; anything else = no readable answer
    print("%s %s: %s" % ("FAILED" if 400 <= e.smtp_code <= 599 else "UNKNOWN", stage, str(e)[:300]))
    sys.exit(0)
except (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused, smtplib.SMTPAuthenticationError,
        smtplib.SMTPNotSupportedError, smtplib.SMTPHeloError) as e:
    print("FAILED %s: %s" % (stage, str(e)[:300]))
    sys.exit(0)
except Exception as e:
    print("%s %s: %s" % ("UNKNOWN" if stage == "send" else "FAILED", stage, (str(e) or type(e).__name__)[:300]))
    sys.exit(0)
try:
    s.quit()
except Exception:
    pass
print("SENT refused=" + ",".join(sorted(refused)))
'''


def relay_cmd(rcpts, size):
    """Run the relay here when this machine holds the SMTP settings, else on MAIL_HOST over ssh."""
    args = ["-c", RELAY, SMTP_ENV, str(size), *rcpts]
    if Path(SMTP_ENV).expanduser().is_file():
        return [sys.executable, *args]
    return ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15", MAIL_HOST, shlex.join(["python3", *args])]


# ssh messages that only appear when it never reached the other side (so the relay never ran).
SSH_NEVER_CONNECTED = re.compile(r"^ssh: (connect to host|Could not resolve)|Permission denied \(|"
                                 r"^Host key verification failed", re.M)


def run_relay(rcpts, data, timeout):
    """(command, completed process). Raises nothing for a missing ssh binary: that is reported here."""
    cmd = relay_cmd(rcpts, len(data))
    try:
        return cmd, subprocess.run(cmd, input=data, capture_output=True, timeout=timeout)
    except FileNotFoundError:
        die(f"cannot run {cmd[0]}. Nothing was sent.")


def check_login():
    """Connect and log in to the SMTP account, send nothing."""
    try:
        cmd, r = run_relay([], b"", 60)
    except subprocess.TimeoutExpired:
        die(f"SMTP check got no answer from {MAIL_HOST} within 60 seconds")
    lines = r.stdout.decode(errors="replace").strip().splitlines()
    err = r.stderr.decode(errors="replace").strip().splitlines()
    where = f"{MAIL_HOST} over ssh" if cmd[0] == "ssh" else "this machine"
    if lines and lines[-1].startswith("OK"):
        print(f"SMTP {lines[-1]} on {where}. Nothing was sent.")
    elif lines:
        die(f"SMTP check on {where} failed: {lines[-1][:200]}")
    else:
        die(f"could not run the check on {where}: {(err or ['exit code %d' % r.returncode])[-1][:200]}")


def send(spec, test_to):
    data, rcpts = build_mime(spec, test_to)
    try:  # well under the 120 s a coding agent's shell allows, so the outcome is always printed
        cmd, r = run_relay(rcpts, data, 100)
    except subprocess.TimeoutExpired:
        die("OUTCOME UNKNOWN (no answer within 100 seconds): the email may have gone out. "
            "Ask one recipient before sending again.", 2)
    lines = r.stdout.decode(errors="replace").strip().splitlines()
    last = lines[-1] if lines else ""
    if last.startswith("SENT"):
        refused = last.partition("refused=")[2]
        print(f"SENT from {SENDER_NAME} <{SENDER}> to {', '.join(rcpts)}")
        if refused:
            print(f"WARNING: the server refused {refused}; only they did not get it. "
                  "Resend to just those addresses, never the whole list.")
        return
    if last.startswith("FAILED"):
        die(f"{last[7:]}. Nothing was sent.")
    err = r.stderr.decode(errors="replace").strip()
    why = err.splitlines()[-1][:200] if err else f"exit code {r.returncode}"
    if cmd[0] == "ssh" and r.returncode == 255 and not lines and SSH_NEVER_CONNECTED.search(err):
        die(f"cannot reach {MAIL_HOST} over ssh ({why}). Nothing was sent.")
    die(f"OUTCOME UNKNOWN ({last or why}): the email may have gone out. Ask one recipient before sending again.", 2)


# ---------- CLI ----------
def load(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        die(f"cannot read {path}: {e}")


def render(page, stem):
    """Desktop and phone PNGs next to the HTML. False when it could not render."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Render failed: no playwright. Run: uv run --no-project --with playwright python3 "
              f"{Path(__file__).resolve()} build ... --render", file=sys.stderr)
        return False
    with sync_playwright() as pw:
        try:
            br = pw.chromium.launch()
        except Exception as e:  # browser build missing for this playwright version
            print(f"Render failed: {str(e).strip().splitlines()[0][:160]}\n"
                  "  Fix: uv run --no-project --with playwright playwright install chromium", file=sys.stderr)
            return False
        for name, width in (("desktop", 680), ("phone", 390)):
            pg = br.new_page(viewport={"width": width, "height": 900})
            pg.goto(page.as_uri())
            pg.screenshot(path=str(page.with_name(f"{stem}-{name}.png")), full_page=True)
            print(f"Rendered {page.with_name(f'{stem}-{name}.png')}")
        br.close()
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("build", "send", "check"), help="check: log in to the SMTP account, send nothing")
    ap.add_argument("spec", nargs="?")
    ap.add_argument("--out", help="build: folder for the preview (default: next to the spec)")
    ap.add_argument("--render", action="store_true", help="build: also save desktop and phone PNGs (needs playwright)")
    ap.add_argument("--test", metavar="ADDRESS", help="send: one copy to ADDRESS only, subject marked [TEST]")
    ap.add_argument("--yes", action="store_true", help="send: really send to the spec's recipients")
    ap.add_argument("--external", action="store_true", help=f"send: allow addresses outside @{DOMAIN}")
    ap.add_argument("--allow", action="append", default=[], metavar="WORD",
                    help="accept one flagged word or phrase as written (repeatable): only the plain, exact term")
    a = ap.parse_args()
    if a.cmd == "check":
        return check_login()
    if not a.spec:
        ap.error(f"{a.cmd} needs a spec file")
    spec = load(a.spec)
    errs = check(spec, sending=a.cmd == "send" and not a.test, allow=a.allow, external=a.external)
    if a.test and not valid_email(a.test):
        errs.append(f"--test {a.test!r} is not an email address")
    elif a.test and not a.external and not a.test.lower().endswith("@" + DOMAIN):
        errs.append(f"--test {a.test} is outside @{DOMAIN}. Pass --external only if the user asked for that")
    if errs:
        die("fix these first:\n  " + "\n  ".join(errs))
    if a.cmd == "build":
        stem = Path(a.spec).stem
        out = Path(a.out or Path(a.spec).resolve().parent)
        out.mkdir(parents=True, exist_ok=True)
        page = out / f"{stem}.html"
        page.write_text(build_html(spec, "data:image/png;base64," + base64.b64encode(LOGO.read_bytes()).decode()),
                        encoding="utf-8")
        print(f"Wording check passed. Wrote {page}")
        if a.render and not render(page, stem):
            sys.exit(1)
    elif a.test or a.yes:
        send(spec, a.test)
    else:
        print("Dry run. Nothing sent (add --test ADDRESS or --yes):")
        via = "this machine" if relay_cmd([], 0)[0] != "ssh" else f"{MAIL_HOST} over ssh"
        print(f"  from: {SENDER_NAME} <{SENDER}>, Amazon SES SMTP on {via}")
        for k in ("to", "cc", "bcc", "reply_to"):
            if spec.get(k):
                print(f"  {k}: {', '.join(spec[k])}")
        print(f"  subject: {spec['subject']}\n  importance: {spec.get('importance', 'normal')}")


if __name__ == "__main__":
    main()
