#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
cat > users.py <<'FIXTURE'
def find_user(users, name):
    for user in users:
        if user["name"] == name:
            return user
    return None
FIXTURE
cat > orders.py <<'FIXTURE'
def order_total(order):
    return sum(line["price"] * line["quantity"] for line in order["lines"])
FIXTURE
git init -q
git config user.email eval@example.com
git config user.name Eval
git add -A
git commit -qm 'Initial version'
cat > users.py <<'FIXTURE'
def find_user(users, name):
    for i in range(0, len(users)):
        if users[i]["name"] == name:
            found = True
            return users[i]
        else:
            found = False
    if found == False:
        return None
FIXTURE
