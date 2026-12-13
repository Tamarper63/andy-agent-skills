#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
cat > accounts.py <<'FIXTURE'
import notifications

ACCOUNTS = {}


def open_account(email):
    ACCOUNTS[email] = {"active": True}
    notifications.welcome(email)


def is_active(email):
    return ACCOUNTS.get(email, {}).get("active", False)
FIXTURE
cat > notifications.py <<'FIXTURE'
import accounts


def welcome(email):
    if accounts.is_active(email):
        print("Welcome", email)


def suspend(email):
    accounts.ACCOUNTS[email]["active"] = False
FIXTURE
