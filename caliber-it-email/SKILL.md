---
name: caliber-it-email
description: Send a Caliber Completions branded email on behalf of the IT team from no-reply@calibercompletions.com (the Amazon SES SMTP account on UBNT01), with the wording checked for AI filler and a one-click way for the reader to do what the email asks. Use when the user wants to email a person, a group or all staff on behalf of Caliber IT, such as an IT notice, outage, password or MFA change, device or software request, or security warning, or asks to send something "from IT".
---

# Caliber IT email

`scripts/it_mail.py` (stdlib Python) builds the branded email, checks the wording and sends it as `Caliber IT <no-reply@calibercompletions.com>`. The SES SMTP account lives in `~/.config/pulse-ops-standup/smtp.env` on UBNT01. Off UBNT01, the script pipes the finished message to it over `ssh UBNT01`, so the password never leaves that machine. `<skill-dir>` below is this skill's folder.

First use on a machine: `python3 <skill-dir>/scripts/it_mail.py check` logs in to the SMTP account and sends nothing. Its error says whether ssh to UBNT01 or the SMTP login failed. Never print or copy `smtp.env`.

## Workflow

1. **Get the facts.** Who gets it, who should get the replies, what changes, when, what the reader must do and by when, and where to get help. Ask only for what is missing, in one question.
2. **Write the spec.** Copy `<skill-dir>/assets/example.json` into the job's work folder and fill it in. One email asks for one action. Lead with the change and the date. `reply_to` is required because no-reply@ collects nothing: use the requester or the team that handles the replies.
3. **De-slop every line.** Run the `prose-anti-slop` skill over all reader-facing text in the spec (subject, preheader, title, intro, steps, sections, closing) and apply its fixes. Professional and plain: short sentences, "you", the on-screen names of buttons and menus in **bold**, no hype, no emoji, no em dashes.
4. **Build and look.**
   ```bash
   uv run --no-project --with playwright python3 <skill-dir>/scripts/it_mail.py build spec.json --out <dir> --render
   ```
   The build runs the wording check and stops on any hit. Reword the line. Use `--allow "<word>"` only when the flagged word is the exact plain term (a product or menu name, "elevated rights"), and pass the same `--allow` flags to `send`. Open `<name>-desktop.png` and `<name>-phone.png` and fix anything cut off or crowded. If the render fails on a missing browser, run the fix it prints.
5. **Show the user** the desktop PNG, the subject, the recipients and the reply address, and get a yes for those recipients.
6. **Test send** to the requester, then wait for them to say the copy looks right in Outlook:
   ```bash
   python3 <skill-dir>/scripts/it_mail.py send spec.json --test <requester's address>   # one copy, subject marked [TEST]
   ```
7. **Send** after that OK:
   ```bash
   python3 <skill-dir>/scripts/it_mail.py send spec.json --yes
   ```
   It prints `SENT from Caliber IT <no-reply@calibercompletions.com> to ...`. `send` with neither flag only prints what it would send.

`send` always prints its outcome within 100 seconds, inside the shell tool's default limit. Read that line before doing anything else:
- `OUTCOME UNKNOWN` (exit code 2: the connection dropped mid-send) or no outcome line at all: the email may already be out. Ask one recipient whether it arrived before anyone sends again.
- `WARNING: the server refused ...`: everyone else got it. Resend to just those addresses, never the whole list.
- Any other error says "Nothing was sent". Fix it and send again.

## Make the action easy

- Put the one thing they must do in `action`: the deadline, how long it takes, numbered steps, and a button that opens the exact page (a deep link, never a home page).
- Name the button by what it does in 30 characters or fewer ("Start setup", "Book a time"), never "Click here".
- Add `confirm` when IT needs to know it is done. It renders a second button that opens a reply to `reply_to[0]` with the subject filled in.
- Nothing to do? Say so in the intro ("No action needed. This is a heads-up.") and leave `action` out.

## Spec reference

| Key | What it holds |
|---|---|
| `to`, `cc`, `bcc` | Lists of `@calibercompletions.com` addresses, 50 at most in total. More than 10 in `to` + `cc` is refused: use a group address or `bcc`. Outside addresses need `--external`, used only when the user asked for it |
| `reply_to` | Required. Where replies and the confirm button go |
| `subject` | Up to 78 characters, says what and when ("Set up Authenticator by Friday, Dec 12") |
| `preheader` | The inbox preview line under the subject |
| `label`, `eyebrow` | Header tag (default `IT Team`) and the small line above the title |
| `title`, `intro` | Headline, then paragraphs |
| `action` | `title`, `deadline`, `time`, `steps`, `button {label, url}`, `confirm {label, subject, note?}` |
| `sections` | `[{title, blocks}]`; blocks: `p {text}`, `bullets {items}`, `steps {items}`, `details {rows: [[label, value]]}`, `note {text}`, `button {label, url}` |
| `closing`, `signoff` | Paragraphs; signoff defaults to `Thanks,` / `Caliber IT` |
| `importance` | `low`, `normal` (default) or `high`. Use `high` only for outages and security |

Body text supports `**bold**` and `[label](url)` with `https://`, `mailto:` or `tel:`. Button URLs take `https://` or `mailto:`. The subject, preheader and button text are plain text. Every email also carries a plain-text copy, built from the same spec.

## Rules

- Never put a password, code or secret in an email.
- SES keeps no Sent Items. Keep the spec in the job's work folder as the record of what went out.
- Keep specs and previews out of this skill's folder.
- Self-test after changing the script: `python3 <skill-dir>/scripts/selftest.py`.
