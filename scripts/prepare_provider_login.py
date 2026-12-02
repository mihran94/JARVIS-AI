"""Open one provider's browser profile, so the owner can sign in by hand.

JARVIS never signs in, never types a password and never copies a session
between providers. Each provider has its own profile, and the owner signs
in that profile once, in the visible window, with their own account.

WHAT THIS SCRIPT DOES
    * works out the profile this provider uses — the same one the browser
      agent uses, from the same data directory,
    * opens the real browser at the provider's page with that profile, on
      the screen, for the owner to use,
    * waits until the owner closes the window,
    * reports whether the profile now holds a session for that provider,
      so there is evidence the sign-in happened without ever reading a
      password.

Usage:
    python scripts/prepare_provider_login.py gemini
    python scripts/prepare_provider_login.py chatgpt

Run one provider at a time, and only when the owner is at the machine.
"""
from __future__ import annotations

import argparse
import asyncio
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

#: Where each provider's page is, and the cookie that says it is signed in.
PROVIDERS = {
    'gemini': {'url': 'https://gemini.google.com/app', 'cookie': 'SSID'},
    'chatgpt': {'url': 'https://chatgpt.com/', 'cookie': '__Secure-next-auth.session-token'},
}


def data_root():
    """The data directory the app uses, and the profiles inside it."""
    from core.runtime_profile import data_directory

    return Path(data_directory())


def profile_path(provider):
    """The profile this provider uses — the same one the browser agent uses."""
    from automation.provider_session import provider_profile

    return provider_profile(data_root(), provider)


async def open_and_wait(profile, url, seconds):
    """Open the browser at the page and wait for the owner to close it."""
    from playwright.async_api import async_playwright
    from automation import browser

    driver = await async_playwright().start()
    try:
        context = await driver.chromium.launch_persistent_context(
            str(profile), headless=False, accept_downloads=True, timeout=60000,
            **browser.system_browser())
        page = context.pages[0] if context.pages else await context.new_page()
        await page.goto(url, wait_until='domcontentloaded', timeout=60000)
        print(f'The browser is open at {url}.', flush=True)
        print('Sign in with your own account, then close the window.', flush=True)
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            await asyncio.sleep(1.0)
            if not context.pages:
                break
        cookies = []
        try:
            cookies = context.cookies()
        except Exception:
            pass
        try:
            await context.close()
        except Exception:
            pass
        return cookies
    finally:
        try:
            await driver.stop()
        except Exception:
            pass


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('provider', choices=sorted(PROVIDERS),
                        help='the provider whose profile is opened')
    parser.add_argument('--minutes', type=int, default=20,
                        help='how long to wait for the owner')
    args = parser.parse_args(argv)

    if os.name != 'nt':
        print('The provider sign-in is a Windows action.')
        return 2

    target = PROVIDERS[args.provider]
    profile = profile_path(args.provider)
    profile.mkdir(parents=True, exist_ok=True)
    print(f'profile: {profile}', flush=True)
    print(f'page:    {target["url"]}', flush=True)

    try:
        cookies = asyncio.run(open_and_wait(profile, target['url'], args.minutes * 60))
    except Exception as error:
        print(f'The browser could not be opened: {error}')
        return 1

    names = {cookie.get('name', '') for cookie in cookies}
    signed_in = target['cookie'] in names
    print()
    print(f'the profile now holds {len(cookies)} cookie(s)')
    if signed_in:
        print(f'{args.provider} looks signed in: the session cookie is there.')
    else:
        print(f'{args.provider} does not look signed in yet: no {target["cookie"]} '
              'cookie was left in the profile.')
    return 0 if signed_in else 2


if __name__ == '__main__':
    raise SystemExit(main())
