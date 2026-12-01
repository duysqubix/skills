---
name: caliber-it-email
description: Send a Caliber Completions branded email from the IT team mailbox (juanito@calibercompletions.com) through the Microsoft Graph API, with the wording checked for AI filler and a one-click way for the reader to do what the email asks. Use when the user wants to email a person, a group or all staff on behalf of Caliber IT, such as an IT notice, outage, password or MFA change, device or software request, or security warning, or asks to send something "from IT" or "from juanito@".
---

# Caliber IT email

`scripts/it_mail.py` (stdlib Python) builds the branded HTML, checks the wording and sends it as `juanito@calibercompletions.com` through Microsoft Graph `sendMail`, app-only. `<skill-dir>` below is this skill's folder.

Credentials live in `~/.config/caliber-it-email/graph.env` (mode 600). When the script says they are missing, walk the user through [SETUP.md](SETUP.md); a tenant admin does part of it once. The user types the secret into that file. Never ask for it in chat, never `echo` it, never print the file: chats sync to other machines.

## Workflow

1. **Get the facts.** Who gets it, what changes, when, what the reader must do and by when, and where to get help. Ask only for what is missing, in one question.
2. **Write the spec.** Copy `<skill-dir>/assets/example.json` into the job's work folder and fill it in. One email asks for one action. Lead with the change and the date.
3. **De-slop every line.** Run the `prose-anti-slop` skill over all reader-facing text in the spec (subject, preheader, title, intro, steps, sections, closing) and apply its fixes. Professional and plain: short sentences, "you", the on-screen names of buttons and menus in **bold**, no hype, no emoji, no em dashes.
4. **Build and look.**
   ```bash
   uv run --no-project --with playwright python3 <skill-dir>/scripts/it_mail.py build spec.json --out <dir> --render
   ```
   The build runs the wording check and stops on any hit. Reword the line. Use `--allow "<word>"` only when the flagged word is the exact plain term (a product or menu name, "elevated rights"), and pass the same `--allow` flags to `send`. Open `<name>-desktop.png` and `<name>-phone.png` and fix anything cut off or crowded. If the render fails on a missing browser, run the fix it prints.
5. **Show the user** the desktop PNG, the subject and the recipients, and get a yes for those recipients.
6. **Test send** to the requester, then wait for them to say the copy looks right in Outlook:
   ```bash
   python3 <skill-dir>/scripts/it_mail.py send spec.json --test <requester's address>   # one copy, subject marked [TEST]
   ```
7. **Send** after that OK:
   ```bash
   python3 <skill-dir>/scripts/it_mail.py send spec.json --yes
   ```
   It prints `SENT from juanito@calibercompletions.com to ...`. `send` with neither flag only prints what it would send.

If a send exits with `OUTCOME UNKNOWN` (exit code 2: the connection dropped or Graph answered 5xx), the email may already be out. Ask the user to check Sent Items in the IT mailbox before anyone sends again. Any other error says "Nothing was sent" and names the SETUP.md step that fixes it.

## Make the action easy

- Put the one thing they must do in `action`: the deadline, how long it takes, numbered steps, and a button that opens the exact page (a deep link, never a home page).
- Name the button by what it does in 30 characters or fewer ("Start setup", "Book a time"), never "Click here".
- Add `confirm` when IT needs to know it is done. It renders a second button that opens a reply with the subject filled in, addressed to `reply_to[0]` or the IT mailbox.
- Nothing to do? Say so in the intro ("No action needed. This is a heads-up.") and leave `action` out.

## Spec reference

| Key | What it holds |
|---|---|
| `to`, `cc`, `bcc`, `reply_to` | Lists of `@calibercompletions.com` addresses. More than 10 in `to` + `cc` is refused: use a group address or `bcc`. Outside addresses need `--external`, used only when the user asked for it |
| `subject` | Up to 78 characters, says what and when ("Set up Authenticator by Friday, Dec 12") |
| `preheader` | The inbox preview line under the subject |
| `label`, `eyebrow` | Header tag (default `IT Team`) and the small line above the title |
| `title`, `intro` | Headline, then paragraphs |
| `action` | `title`, `deadline`, `time`, `steps`, `button {label, url}`, `confirm {label, subject, note?}` |
| `sections` | `[{title, blocks}]`; blocks: `p {text}`, `bullets {items}`, `steps {items}`, `details {rows: [[label, value]]}`, `note {text}`, `button {label, url}` |
| `closing`, `signoff` | Paragraphs; signoff defaults to `Thanks,` / `Caliber IT` |
| `importance` | `low`, `normal` (default) or `high`. Use `high` only for outages and security |

Body text supports `**bold**` and `[label](url)` with `https://`, `mailto:` or `tel:`. Button URLs take `https://` or `mailto:`. The subject, preheader and button text are plain text.

## Rules

- Replies go to the IT mailbox unless `reply_to` is set. Set it when a person has to see the replies.
- Copies land in the IT mailbox's Sent Items.
- Never put a password, code or secret in an email.
- Keep specs and previews in the job's work folder or the session scratchpad, not in this skill's folder.
- Self-test after changing the script: `python3 <skill-dir>/scripts/selftest.py`.
