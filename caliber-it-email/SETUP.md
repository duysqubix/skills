# One-time setup

The script sends through an Entra app with the client-credentials flow. A tenant admin (Exchange Administrator plus Application Administrator, or Global Administrator) does steps 1 to 3 once. Every machine that sends needs step 4.

## 1. The mailbox

`juanito@calibercompletions.com` must be an Exchange Online mailbox. A shared mailbox works and needs no license:

Exchange admin center → **Recipients** → **Mailboxes** → **Add a shared mailbox**. Its display name is the sender name people see, for example `Caliber IT`. Add the IT team as members so they can read the replies.

## 2. The app

Entra admin center → **App registrations** → **New registration**, for example `Caliber IT Mail`, single tenant. Then:

- Copy the **Application (client) ID** and the **Directory (tenant) ID** from its overview.
- **Certificates & secrets** → **New client secret**. Copy the **Value** right away; Entra shows it once. Note the expiry date.
- Leave **API permissions** without `Mail.Send`. Step 3 grants it for one mailbox.

## 3. Let the app send as that mailbox only

Exchange RBAC for Applications scopes the permission to one mailbox (it replaces application access policies). In PowerShell with the ExchangeOnlineManagement module:

```powershell
Connect-ExchangeOnline
# ObjectId comes from Entra → Enterprise applications → the app (not App registrations)
New-ServicePrincipal -AppId <client-id> -ObjectId <enterprise-app-object-id> -DisplayName "Caliber IT Mail"
New-ManagementScope -Name "Caliber IT mailbox" -RecipientRestrictionFilter "PrimarySmtpAddress -eq 'juanito@calibercompletions.com'"
New-ManagementRoleAssignment -App <client-id> -Role "Application Mail.Send" -CustomResourceScope "Caliber IT mailbox"
Test-ServicePrincipalAuthorization -Identity <client-id> -Resource juanito@calibercompletions.com
```

The last line should show the role as in scope for that mailbox. Exchange caches app permissions, so a send can still fail with `ErrorAccessDenied` for 30 minutes to 2 hours after a change.

Do not also grant Microsoft Graph `Mail.Send` (Application) with admin consent in Entra. Microsoft documents Entra grants and RBAC grants as additive: with the Entra grant in place, the secret can send as every mailbox in the tenant and the scope above restricts nothing.

## 4. The credentials file (each machine)

```bash
mkdir -p ~/.config/caliber-it-email
install -m 600 /dev/null ~/.config/caliber-it-email/graph.env
nvim ~/.config/caliber-it-email/graph.env
```

```bash
GRAPH_TENANT_ID=<directory-tenant-id>
GRAPH_CLIENT_ID=<application-client-id>
GRAPH_CLIENT_SECRET=<secret-value>
```

Type or paste the values into the editor yourself. Don't paste the secret into an agent chat: chats are saved and synced to other machines. The script refuses the file when other users can read it, and environment variables with the same names win over the file. Keep a copy of the three values in Bitwarden (the `bw-secrets` skill) so the next machine can be set up without a new secret.

Check it with a test send to yourself:

```bash
python3 <skill-dir>/scripts/it_mail.py send <skill-dir>/assets/example.json --test <your address>
```

## When something fails

| The script says | Cause | Fix |
|---|---|---|
| `missing GRAPH_...` | No credentials on this machine | Step 4 |
| `token request failed ...` | Wrong tenant ID, client ID or secret, or the secret expired (the message names which) | Copy the IDs again from the app's overview; make a new secret if it expired |
| `ErrorAccessDenied` / `ErrorSendAsDenied` | The app may not send as this mailbox | Step 3; wait for the cache after a change |
| `ErrorInvalidUser`, `ResourceNotFound`, `MailboxNotEnabledForRESTAPI` | The address is not an Exchange Online mailbox | Step 1 |
| `ErrorInvalidRecipients` | A recipient address is wrong | Fix the spec |

Secrets expire. Before the date noted in step 2, add a new secret, update every machine's file and Bitwarden, then delete the old secret.
