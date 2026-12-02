# Google Cloud OAuth for JARVIS M-CORE — the owner's own steps

Author: M. Mihran (owner) · 2 December 2026
For: pull request #148 and the live acceptance of 2 December 2026

This is the whole of the Google Cloud side, in the order it has to be
done. It takes about fifteen minutes, once, on the machine that runs
JARVIS.

**What you are making:** one OAuth client of your own, for the Google
Cloud project you choose. JARVIS never asks for a Google password. You
sign in at Google, in Google's own window, and only an authorization
code comes back to this machine.

---

## The whole thing, one step at a time

Do these nine steps in order. Each one says what to do, what you should
see, and how you know it is finished. The detail is in the numbered
sections below; this is the short path.

| # | Do this | You should see | It is done when |
| --- | --- | --- | --- |
| 1 | Open <https://console.cloud.google.com> and make a project called **JARVIS** | a project with no name yet | the project picker shows **JARVIS** |
| 2 | Menu → **Google Auth platform** → **Overview** → user type **External** | the audience form | the app is created and saved |
| 3 | **Test users** → **Add users** → your own Gmail address | your address in the list | you are the only test user |
| 4 | Menu → **APIs & Services** → **Library**, and enable the eight APIs of section 3 | each API page says **Manage** | Calendar, Tasks, Gmail, People, Drive, Docs, Sheets and Meet are on |
| 5 | Menu → **Google Auth platform** → **Clients** → **Create client** → **Desktop app** → name it → **Create** | a dialog with a **client id** and a **client secret** | both are copied somewhere safe |
| 6 | Start JARVIS → **Personal Assistant** → **Set up Google account…** → paste the client id and the secret → **Save and continue** | *The client is saved.* | the wizard moves to **which service** |
| 7 | Pick **Google Calendar**, leave *Allow changes* unticked → **Continue to Google** | your browser opens Google's own page | you are on Google's sign-in page |
| 8 | Sign in at Google and allow the one permission | a small page saying the service is connected | the wizard says **Google Calendar is connected** |
| 9 | Say **"brief me"** | the next appointment, or that there is none | the panel shows **Google Calendar — connected** |

Then, one service at a time, repeat steps 7 and 8 for Tasks, Gmail,
Contacts, Drive, Docs, Sheets and Meet.

**One thing to know before you start:** while the app is in *Testing*,
an External app requesting these scopes gets refresh tokens that expire
after seven days. Reconnect when asked. Publishing changes that testing
limit, but does not prevent revocation or other token expiry.

---

## 1. Choose or make a project

1. Open <https://console.cloud.google.com>.
2. At the top, the **project picker**. Choose **New Project**.
3. Name it something you will recognise later — `JARVIS on this laptop`
   is fine. **Create**.

If you already have a project you want to use, pick that one instead.

---

## 2. The consent screen

The console now calls this the **Google Auth platform**. The older name
is *APIs & Services → OAuth consent screen*; it is the same page.

1. Menu → **Google Auth platform** → **Overview**.
2. In **Audience**, set the user type to **External**.
3. Fill in: app name `JARVIS`, your own email, and the usual support
   details. **Create**.
4. In **Test users**, choose **Add users** and add **your own Google
   address**. While the app is in *Testing*, only the test users can
   connect it — and you are the only one who needs to.
5. Click **Save and continue**.

You can skip the *scopes* step here. JARVIS asks for each scope itself,
one service at a time, when you connect that service.

---

## 3. Turn on the APIs you are going to use

Menu → **APIs & Services** → **Library**. Search for each one, open it,
and press **Enable**.

| JARVIS service | The API to enable |
| --- | --- |
| Google Calendar | **Google Calendar API** |
| Google Tasks | **Google Tasks API** |
| Gmail | **Gmail API** |
| Google Contacts | **People API** |
| Google Drive | **Google Drive API** |
| Google Docs | **Google Docs API** |
| Google Sheets | **Google Sheets API** |
| Google Meet | **Google Meet API** |

An API that is not enabled gives *Google refused the request (403)* the
first time that service is used. Enabling them takes one click each.

---

## 4. Create the OAuth client

1. Menu → **Google Auth platform** → **Clients**.
2. **Create client**.
3. **Application type**: **Desktop app**.
4. **Name**: `JARVIS on this laptop`. **Create**.
5. The **client id** and the **client secret** are shown. Copy both.

Two things to know:

* The **client secret is shown once**. If you lose it, delete the client
  and make another one — that is the only way to get it again.
* A desktop client is a *public* client. The secret cannot be kept
  secret in a program that runs on a laptop. That is why JARVIS uses
  **PKCE** — the authorization code is useless without a code verifier
  that never leaves this machine.

**No redirect URI has to be registered.** A desktop client may use the
loopback address `http://127.0.0.1:<port>/oauth2/callback`, and the
port is chosen at random for every connection.

---

## 5. Put them into JARVIS

1. Start JARVIS and open the **Personal Assistant** panel.
2. **Set up Google account…**
3. Paste the **client id** into *Client id*.
4. Paste the **client secret** into *Client secret*.
5. **Save and continue**.

The secret goes into the **Windows Credential Manager**. It is not
written to the ordinary store, it is not logged, and it is not shown
again — the field is cleared as soon as it is saved.

Where the two halves live:

| What | Where | Is it a secret? |
| --- | --- | --- |
| Client id | the ordinary store, `google:client_id` | No — it appears in the address bar |
| Client secret | the Windows Credential Manager, `google:client-secret` | Yes |
| The token of each service | the Windows Credential Manager, `google-account:<service>` | Yes |
| The fact that a service is connected | the ordinary store, `google:account` | No |

---

## 6. Connect one service

1. Still in the wizard: **Continue to Google**.
2. Choose the service, and whether JARVIS may make changes. The exact
   permissions are shown before anything is asked of Google.
3. Your browser opens Google's own page. Sign in there. Allow the one
   permission.
4. Google sends the code back to `127.0.0.1` on this machine, and the
   wizard says the service is connected.

**One service at a time.** Reading is the default. *Allow JARVIS to make
changes* asks for the write scope on top of the read scope, and only for
the service in front of you.

---

## 7. What each service asks for

| Service | Read scope | Write scope (only if you ask for it) |
| --- | --- | --- |
| Calendar | `calendar.readonly` | `calendar` |
| Tasks | `tasks.readonly` | `tasks` |
| Gmail | `gmail.readonly` | `gmail.compose` |
| Contacts | `contacts.readonly` | `contacts` |
| Drive | `drive.readonly` | `drive` |
| Docs | `documents.readonly` | `documents` |
| Sheets | `spreadsheets.readonly` | `spreadsheets` |
| Meet | `meetings.space.readonly` | — |
| Maps | No OAuth; API key for Routes and Geocoding | — |

Gmail draft creation requires `gmail.compose`. Google includes send authority
in that scope; it is **not** a draft-only OAuth permission. JARVIS enforces
its no-send restriction at the HTTP request boundary: only message/draft
reads and `POST /gmail/v1/users/me/drafts` are allowed. The wizard states
this before consent. The separate `gmail.send` scope is unnecessary.

Official scope reference: <https://developers.google.com/workspace/gmail/api/auth/scopes>.

---

## 8. Testing mode, the seven days, and revocation

Three things end a connection, and the tree handles each of them without
pretending.

| What happened | What the owner sees | What to do |
| --- | --- | --- |
| The **access token** reached its hour | nothing — it is refreshed quietly, before the call | nothing |
| The **grant** ran out (testing mode lasts seven days) | *Google ended the grant for Google Calendar. A grant made while the app is in testing mode lasts seven days. Publish the app, or connect it again.* | publish the app, or connect the service again |
| The owner **revoked** the app at their Google account | the same message | connect the service again |
| The service was **disconnected** in the panel | *Google Calendar is not connected. The owner has to connect it first.* | connect it again |

When a grant ends, the token is **thrown away**. The tree does not keep
a token that Google will not take, and it never says a service is
connected when it is not.

**Publishing the app** (changes the testing expiry policy; verification may be required):

1. Menu → **Google Auth platform** → **Audience**.
2. **Publish app**. Confirm the warning about a personal-use app.
3. The app is then *In production*, and a grant no longer expires.

**Revoking by hand** (to be sure nothing is left behind):

1. <https://myaccount.google.com/permissions> — the third-party access list.
2. Remove **JARVIS**.
3. In the Personal Assistant panel, disconnect the service too. The token
   on this machine is thrown away at once.

## 9. When it does not work

| What you see | What it means | What to do |
| --- | --- | --- |
| *The Google client id is not configured* | The wizard has no client id yet | Do steps 4 and 5 |
| *This app is not verified* | The app is in *Testing* and is not published | Nothing — you are a test user |
| *Google refused the request (403)* | The API is not enabled for the project | Do step 3 for that one API |
| *Google rejected the connection* | The token expired | Disconnect and connect again |
| *That Google sign-in does not match a waiting request* | The browser went to an old tab | Start the connection again from the wizard |
| *That Google sign-in took too long* | More than ten minutes passed | Start it again |

---

## 10. Never

* Do not paste the client secret into a chat, an issue, or a log.
* Do not put the secret in the ordinary store. The wizard does not, and
  the tree keeps it out on purpose.
* Do not use a *Web application* client. A desktop client is the right
  kind, and it needs no registered redirect URI.

---

## 11. Prove it

With the services connected, run this on the machine:

```
python scripts/google_live_check.py
```

It prints one observable fact per line — the name of the next
appointment, the number of tasks, the title of the first draft — and
never prints a token, a key or a secret. The full sheet is in
`docs/GOOGLE_ACCOUNT_ACCEPTANCE_2026_12_02.md`.

## Current acceptance handoff

Use the existing project; do not make a second OAuth client if a **Desktop app**
client is already configured. Never paste the secret or API key into chat.

Start with Calendar read-only. After the wizard reports connected, run:

```cmd
python scripts\google_live_check.py
```

Then connect Tasks, Gmail, Contacts, Drive, Docs, Sheets and Meet one at a time.
Use an existing accessible Doc and Sheet so reads can be observed. Meet has no
API to list all spaces: provide an existing meeting code for `spaces.get`:

```cmd
python scripts\google_live_check.py --meet-space abc-defg-hij
```

Only when you explicitly want one test draft and one billable Maps request:

```cmd
python scripts\google_live_check.py --draft --briefing --location --maps --meet-space abc-defg-hij
```

These are owner-run steps, **not completed acceptance results**. A saved key
alone is not a successful Maps API call. A synthetic bridge probe is not a
genuine iPhone location test. See `FINAL_GOOGLE_WINDOWS_ACCEPTANCE_2026_12_02.md`.
