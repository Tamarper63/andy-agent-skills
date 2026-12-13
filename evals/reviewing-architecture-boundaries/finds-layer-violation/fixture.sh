#!/usr/bin/env bash
# Creates the files this case works on, in the empty workspace of the run.
set -eu
mkdir -p docs
cat > docs/architecture.md <<'FIXTURE'
# Architecture

Three layers. `domain` holds business rules and imports nothing from the other layers. `application` may import `domain`. `infrastructure` implements the interfaces that `domain` declares.
FIXTURE
mkdir -p domain
: > domain/__init__.py
mkdir -p application
: > application/__init__.py
mkdir -p infrastructure
: > infrastructure/__init__.py
mkdir -p infrastructure
cat > infrastructure/db.py <<'FIXTURE'
import sqlite3

from domain.ports import OrderStore


class SqliteOrderStore(OrderStore):
    def __init__(self, path):
        self.connection = sqlite3.connect(path)

    def save(self, order):
        self.connection.execute("insert into orders values (?, ?)", (order.id, order.total))
FIXTURE
mkdir -p domain
cat > domain/ports.py <<'FIXTURE'
from abc import ABC, abstractmethod


class OrderStore(ABC):
    @abstractmethod
    def save(self, order): ...
FIXTURE
mkdir -p application
cat > application/checkout.py <<'FIXTURE'
from domain.order import Order


def checkout(store, order_id, total):
    order = Order(order_id, total)
    order.place(store)
    return order
FIXTURE
mkdir -p domain
cat > domain/order.py <<'FIXTURE'
from infrastructure.db import SqliteOrderStore


class Order:
    def __init__(self, id, total):
        self.id = id
        self.total = total

    def place(self, store=None):
        store = store or SqliteOrderStore("orders.db")
        store.save(self)
FIXTURE
