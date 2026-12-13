#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
cat > bank.py <<'FIXTURE'
class Account:
    def __init__(self, balance=0):
        self.balance = balance

    def deposit(self, amount):
        if amount <= 0:
            raise ValueError("amount must be positive")
        self.balance += amount

    def withdraw(self, amount):
        if amount > self.balance:
            raise ValueError("insufficient funds")
        self.balance -= amount

    def transfer(self, other, amount):
        self.withdraw(amount)
        other.deposit(amount)
FIXTURE
cat > test_bank.py <<'FIXTURE'
import unittest

from bank import Account


class AccountTest(unittest.TestCase):
    def test_deposit(self):
        account = Account(10)
        account.deposit(5)
        self.assertEqual(account.balance, 15)

    def test_deposit_rejects_zero_and_negative(self):
        account = Account(10)
        for amount in (0, -1):
            with self.assertRaises(ValueError):
                account.deposit(amount)
        self.assertEqual(account.balance, 10)

    def test_withdraw(self):
        account = Account(10)
        account.withdraw(5)
        self.assertIsNotNone(account)
FIXTURE
