# Library Management System

## Objective

Manage library accounts, books, copies, loans and overdue fines through
independently runnable REST services behind one API Gateway.

## Technology

- Python 3.11+, FastAPI and Uvicorn
- PostgreSQL with one database owned by each service
- SQLAlchemy 2.x and a separate Alembic migration history per service
- Pydantic request/response validation
- bcrypt password hashing and expiring JWTs
- Pytest and HTTPX tests

## Services

1. Auth & Membership — accounts, roles, member profiles and borrowing limits
2. Catalogue — authors, categories, books and physical copies
3. Circulation — issue, return, renew and loan history
4. Fine Management — overdue charges and payments
5. Reporting — most-borrowed titles and member activity
6. API Gateway — forwards client calls to the five services

The roles are `LIBRARIAN` and `MEMBER`. Members can only access their own
membership, loan and fine records. Reservations, notifications and CSV export
are stretch goals and are not part of this implementation.
