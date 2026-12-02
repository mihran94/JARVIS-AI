# Google Maps for JARVIS M-CORE — the APIs, the key, and the owner's limit

Author: M. Mihran (owner) · 2 December 2026
For: pull request #148 and the live acceptance of 2 December 2026

Maps is the one part of the Google work that is **billed per call**.
This page is the whole of it: which APIs to turn on, how to keep the
cost inside a number the owner has approved, and where the key goes.

The default here is the **smallest** set that does the job: a route
estimate and a place lookup, nothing else.

---

## 1. Which APIs to enable

Menu → **APIs & Services** → **Library**.

| API | Why JARVIS wants it | Billable? |
| --- | --- | --- |
| **Routes API** | The journey time for a departure alert | Yes |
| **Geocoding API** | Turning a written place into a position | Yes |

JARVIS uses Routes API `POST /directions/v2:computeRoutes`, with an
`X-Goog-Api-Key` header and a field mask for duration and distance. Directions
API is a separate legacy product, not another name for Routes API. Enable
**Routes API** and **Geocoding API** for this implementation.

**Do not enable the Maps JavaScript API** for this. JARVIS asks for a
route from the server, not from a web page, and the JavaScript API is
billed per map load.

---

## 2. Billing, and the limit on it

Google Maps Platform asks for a billing account. The account may be
free of charge, but it has to exist.

1. Menu → **Billing**. If there is no billing account, **Create
   account**.
2. Attach it to the project: **Link account**.
3. **Budgets and alerts**: **Create a budget**.

The budget is the safety net that Google itself keeps:

| Budget setting | What to put |
| --- | --- |
| Scope | The project |
| Amount | **$10** a month to start with |
| Threshold alerts | **50 %**, **90 %**, **100 %** of the budget |
| Include credits | Off |

A budget is an **alert**, not a switch: Google keeps serving the APIs
after the budget is reached. That is exactly why the app also has a
limit of its own — see section 4. If the owner wants Google itself to
stop serving the project, the way to do that is to remove the billing
account from the project, which is a deliberate act and is not done by
JARVIS.

Prices change; the sheet to read is
<https://developers.google.com/maps/billing-and-pricing/pricing>.

---

## 3. The key, and why no sign-in is needed

Maps is **not** one of the services you connect in the wizard. A
route or a place is paid for with your own **API key**, and the key
is restricted at Google to the Maps APIs. That restriction is the
permission, so:

* there is **no OAuth grant** for Maps, and none is asked for;
* the Personal Assistant panel shows *Google Maps - the API key is
  the permission*;
* the key is stored in the credential manager and sent only to Google
  for the selected API call. It is not put in Maps links or logs.

No Maps OAuth scope is requested here. The iPhone position comes from
its browser geolocation permission, separately from Google API keys.

## 4. The key

1. Menu → **APIs & Services** → **Credentials**.
2. **Create credentials** → **API key**.
3. **Edit API key**:
   * **API restrictions** → **Restrict key** → tick **Routes API** and
     **Geocoding API** (and only those).
   * **Application restrictions**: for direct desktop web-service calls,
     use your fixed public egress IP when available. A dynamic home/mobile
     IP must be updated when it changes. HTTP referrer restrictions belong
     to browser requests, not this desktop HTTP client.

   Leaving application restrictions at **None** leaves the key usable from
   other machines if stolen, even with API restrictions. For changing-IP
   use, a restricted server proxy is the stronger deployment option; it
   is not installed or configured by this PR. API restrictions, provider
   quotas, monitoring and key rotation remain necessary. The app cannot
   inspect or enforce your Cloud Console key restrictions.

4. Copy the key. It starts with `AIza`.

---

## 5. The limit that is JARVIS's own

The key is in the Windows Credential Manager, never in the ordinary
store, never in a log, and never in a receipt. It goes in here:

1. **Personal Assistant** panel → the **Google Maps** group.
2. Paste the key into **API key** and set **Daily call limit** — the
   default is **100** calls a day.
3. **Save Maps settings**.

The limit is enforced in the app, not only in the console:

* the count of the calls made today is shown in the panel
  (*N of M calls used today*);
* the call that would pass the limit is **not made**, and the reason is
  said out loud;
* a refused call costs nothing, because it was never sent.

The limit cannot be raised by anything but the owner, and it starts
again on its own at midnight (UTC).

**What the default of 100 buys.** One journey estimate per appointment
for a working day is well under twenty. A hundred a day leaves room for
asking twice for every appointment, and nothing more.

---

## 6. What the key is used for, and what it is not

| Used for | Never used for |
| --- | --- |
| The route estimate for a departure alert | Anything that is not a route or a place |
| Turning a written address into a position | Advertising, tracking, or profiling |
| — | A Google Maps link the owner clicks (that link carries no key at all) |

The key is never put into a Google Maps link, never printed, and never
put into a receipt. A link the owner clicks is a plain search link, and
it works without any key.

---

## 7. Prove it

1. Put the key in the panel and save. The panel shows
   *Google Maps key: set* and *N of 100 calls used today*.
2. Run the live check with one real Maps call:

   ```
   python scripts/google_live_check.py --maps
   ```

   It prints the place it looked up, the position it found, and how much
   of the daily limit has been used.
3. Say **"how long until my next appointment"**.

Without a key, the answer says the journey time is not known. Without a
route estimate, the departure alert says the leaving time is not known.
Neither is ever guessed.

## 8. The three checks that matter

| Check | Where | What to look for |
| --- | --- | --- |
| The key is **restricted** | Google Cloud console -> Credentials -> your key -> *API restrictions* | only **Routes API** and **Geocoding API** are ticked |
| The **quota** is yours | Google Cloud console -> *APIs & Services* -> *Quotas* -> Routes API | set explicit limits offered for Routes and Geocoding; confirm them in the console |
| The **budget** alerts | Google Cloud console -> **Billing** -> **Budgets and alerts** | a budget of $10 a month with alerts at 50 %, 90 % and 100 % |

The three work together: the console keeps the key from being used for
anything else, the quota keeps a runaway loop from spending much, and
the budget tells you before the month is over. The app's own limit is
the fourth one, and it is the one that holds even if the others are
mis-set.

## What this branch can verify

The app atomically reserves a call before sending it, including concurrent
requests, and counts attempted calls conservatively even on errors. It caps
requests for this local profile; it is **not** a currency cap or protection
against use of a stolen key elsewhere. Provider quotas are separate from
this counter. Budget notifications do not stop billing.

Actual key restrictions, enabled APIs, billing linkage and quotas must be
observed in the owner's Cloud Console. They have not been verified from
this workspace. No paid request has been made here.

References:
- <https://developers.google.com/maps/documentation/routes/compute_route_directions>
- <https://developers.google.com/maps/api-security-best-practices>
- <https://developers.google.com/maps/billing-and-pricing/manage-costs>
