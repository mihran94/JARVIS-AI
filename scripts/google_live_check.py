"""The live check of the owner's own Google account.

WHAT THIS IS
    One program the owner runs on their own machine, once, after the
    Personal Assistant panel has connected the services. It makes the
    smallest real call to each service and prints **one observable fact
    per line** — the name of an appointment, the number of tasks, the
    title of a draft. It is the evidence for the acceptance sheet.

WHAT IT IS NOT
    * It never prints a token, a key or a secret. The tokens stay in the
      credential store and are only ever used as a bearer header.
    * It never sends anything. The one draft it may make is a draft: it
      is not sent, and the permission to send is never asked for.

HOW TO RUN IT
    python scripts/google_live_check.py
    python scripts/google_live_check.py --draft           # also make a draft
    python scripts/google_live_check.py --location        # the last place
    python scripts/google_live_check.py --briefing        # the day ahead
    python scripts/google_live_check.py --maps            # one Maps call

EVERY LINE IS ONE OF
    PASS      the fact was observed
    FAIL      the call was made and refused
    NOT RUN   the service is not connected, so nothing was asked
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.google.accounts import GoogleAccounts, GoogleService  # noqa: E402
from core.google.maps import MapsController  # noqa: E402
from core.google.services import GoogleServices  # noqa: E402

#: The kinds of file that are a Google Doc and a Google Sheet.
DOC_MIME = 'application/vnd.google-apps.document'
SHEET_MIME = 'application/vnd.google-apps.spreadsheet'


def _store():
    from core.runtime_profile import data_directory
    from core.store import Store

    return Store(Path(data_directory()) / 'history.sqlite3')


def _vault():
    from security.vault import Vault

    return Vault()


def _report(name: str, outcome: str, fact: str = '') -> None:
    line = f'{outcome:<8} {name}'
    if fact:
        line += f' — {fact}'
    print(line)


def _guard(name: str, action):
    """Run one check, and report what happened."""
    try:
        fact = action()
    except Exception as error:
        _report(name, 'FAIL', str(error))
        return None
    _report(name, 'PASS', fact)
    return fact


def check_calendar(services):
    events = services.calendar_events(days=1)
    if not events:
        return 'the calendar has no appointment today'
    first = events[0]
    return (f'{len(events)} appointment(s) today; the next is "{first.title}" at '
            f'{first.when()}')


def check_tasks(services):
    tasks = services.tasks()
    if not tasks:
        return 'there is no task'
    titles = ', '.join(task.title for task in tasks[:3])
    return f'{len(tasks)} task(s): {titles}'


def check_contacts(services):
    people = services.contacts(query='')
    if not people:
        return 'the contact list is empty'
    names = ', '.join(person.get('name', '') for person in people[:3])
    return f'{len(people)} contact(s): {names}'


def check_drive(services):
    files = services.drive_files()
    if not files:
        return 'Drive has no file'
    names = ', '.join(item.get('name', '') for item in files[:3])
    return f'{len(files)} file(s): {names}'


def check_gmail(services):
    drafts = services.gmail_drafts()
    if not drafts:
        return 'there is no draft'
    subjects = ', '.join(draft.get('subject', '(no subject)') for draft in drafts[:3])
    return f'{len(drafts)} draft(s): {subjects}'


def check_meet(services):
    spaces = services.meet_spaces()
    if not spaces:
        return 'there is no Meet space'
    return f'{len(spaces)} space(s) on the account'


def check_docs(services):
    """The first Google Doc of the owner, read back."""
    files = [item for item in services.drive_files(limit=50)
             if item.get('mime') == DOC_MIME]
    if not files:
        return 'there is no Google Doc on the Drive'
    document = services.read_document(files[0]['id'])
    words = (document.get('text') or '').split()
    opening = ' '.join(words[:8])
    return f'"{document.get("title") or files[0]["name"]}" opens with: {opening}'


def check_sheets(services):
    """The first Google Sheet of the owner, read back."""
    files = [item for item in services.drive_files(limit=50)
             if item.get('mime') == SHEET_MIME]
    if not files:
        return 'there is no Google Sheet on the Drive'
    sheet = services.read_spreadsheet(files[0]['id'], range='A1:B2')
    values = sheet.get('values') or []
    return f'"{files[0]["name"]}" A1:B2 holds {len(values)} row(s)'


def check_location(location_service):
    location = location_service.last()
    if location is None:
        return 'the phone has not sent a place yet'
    from datetime import datetime, timezone

    taken = datetime.fromtimestamp(location.captured_at, tz=timezone.utc).isoformat()
    return (f'{location.label or "unknown"} from {location.source.label()}, '
            f'accurate to about {int(location.accuracy or 0)} m, taken at {taken}, '
            f'link {location_service.maps_url(location)}')


def check_briefing(assistant):
    """The day ahead: what is next, what is late, what to leave for."""
    from datetime import datetime

    moment = datetime.now()
    briefing = assistant.daily_briefing(now=moment)
    lines = [briefing['text']]
    for reminder in assistant.appointment_reminders(minutes_before=15, now=moment):
        lines.append(f'appointment reminder: {reminder["text"]}')
    for reminder in assistant.departure_reminders(now=moment):
        lines.append(f'departure alert: {reminder["text"]}')
    late, due = assistant.track_task_deadlines(now=moment)
    if late:
        lines.append('late task(s): ' + ', '.join(task.title for task in late[:3]))
    if due:
        lines.append('task(s) due today: ' + ', '.join(task.title for task in due[:3]))
    return ' | '.join(lines)


def check_maps(maps):
    """One real Maps call, so that the key and the limit are both used."""
    if not maps.has_key():
        raise RuntimeError('no Maps key is set')
    result = maps.geocode('Anna Salai, Chennai')
    return (f'{result.get("address")} at {result.get("latitude")}, '
            f'{result.get("longitude")}; {maps.used_today()} of '
            f'{maps.daily_cap()} calls used today')


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--draft', action='store_true',
                        help='also create one Gmail draft (it is not sent)')
    parser.add_argument('--location', action='store_true',
                        help='also show the last place the phone sent')
    parser.add_argument('--briefing', action='store_true',
                        help='also show the day ahead')
    parser.add_argument('--maps', action='store_true',
                        help='also make one Google Maps call')
    arguments = parser.parse_args(argv)

    store = _store()
    try:
        vault = _vault()
    except Exception as error:
        print(f'FAIL     credential store — {error}')
        vault = None
    accounts = GoogleAccounts(store, vault)
    services = GoogleServices(accounts)

    print(f'Google account: {accounts.account().email or "(not connected)"}')
    connected = accounts.connected_services()
    print(f'Connected services: '
          f'{", ".join(service.label() for service in connected) or "none"}')
    print('-' * 72)

    checks = (
        ('Google Calendar', GoogleService.CALENDAR, check_calendar),
        ('Google Tasks', GoogleService.TASKS, check_tasks),
        ('Gmail', GoogleService.GMAIL, check_gmail),
        ('Google Contacts', GoogleService.CONTACTS, check_contacts),
        ('Google Drive', GoogleService.DRIVE, check_drive),
        ('Google Docs', GoogleService.DOCS, check_docs),
        ('Google Sheets', GoogleService.SHEETS, check_sheets),
        ('Google Meet', GoogleService.MEET, check_meet),
    )
    for name, service, action in checks:
        if not accounts.connected(service):
            _report(name, 'NOT RUN', 'the service is not connected')
            continue
        _guard(name, lambda action=action: action(services))

    if arguments.draft:
        if not accounts.account().has(GoogleService.GMAIL, write=True):
            _report('Gmail draft', 'NOT RUN',
                    'Gmail is not connected with permission to make changes')
        else:
            def _draft():
                receipt = services.create_draft(to='jarvis-live-check@example.com',
                                                subject='JARVIS live check',
                                                body='This draft was made by the live check.')
                return (f'{receipt.action} — {receipt.outcome} '
                        f'(source: {receipt.source})')
            _guard('Gmail draft', _draft)

    if arguments.location:
        from core.location import LocationService

        service = LocationService(store)
        _guard('The phone\'s place', lambda: check_location(service))

    if arguments.briefing:
        from core.personal_assistant import PersonalAssistant

        assistant = PersonalAssistant(store, services)
        _guard('The day ahead', lambda: check_briefing(assistant))

    maps = MapsController(services, accounts, store, vault=vault)
    if arguments.maps:
        _guard('Google Maps', lambda: check_maps(maps))
    else:
        _report('Google Maps', 'PASS' if maps.has_key() else 'NOT RUN',
                (f'a key is set; {maps.used_today()} of {maps.daily_cap()} '
                 'calls used today'
                 if maps.has_key() else 'no key is set, so no travel time is estimated'))
    print('-' * 72)
    print('No token, key or secret was printed by this program.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
