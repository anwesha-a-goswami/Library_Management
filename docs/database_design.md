# Database Design

The active system uses five PostgreSQL databases. Each database is owned by
one service, and service code only writes to its own database. IDs crossing a
service boundary are UUIDs; PostgreSQL foreign keys are used only inside a
service database.

## Auth & Membership — `auth_membership`

| Table | Important columns | Constraints and indexes |
| --- | --- | --- |
| `users` | `id UUID`, `email`, `password_hash`, `full_name`, `role`, `is_active`, timestamps | Primary key; unique indexed email |
| `members` | `id UUID`, `user_id`, `membership_no`, contact details, `borrow_limit`, `status`, timestamps | Unique user and membership number; `user_id` foreign key; positive borrow-limit check |

One user has at most one member profile. Librarians are users without a member
profile. Passwords are bcrypt hashes and are never sent back by the API.

## Catalogue — `catalogue`

| Table | Important columns | Constraints and indexes |
| --- | --- | --- |
| `authors` | `id UUID`, `name`, `bio`, timestamps | Unique name |
| `categories` | `id UUID`, `name`, timestamps | Unique name |
| `books` | `id UUID`, `isbn`, `title`, author/category IDs, publisher, year, `is_deleted`, timestamps | Unique ISBN; indexed title; author/category foreign keys |
| `book_copies` | `id UUID`, `book_id`, `barcode`, `status`, shelf, timestamps | Book foreign key; unique indexed barcode; book/status indexes |

One title has one author and category, and can have many physical copies.
Removing a book sets `is_deleted`; it does not erase its catalogue history.

## Circulation — `circulation`

| Table | Important columns | Constraints and indexes |
| --- | --- | --- |
| `loans` | `id UUID`, external member/copy/book IDs, membership/title/barcode snapshots, issue/due/return dates, renewal count, status, timestamps | Member, copy, book, due-date and status indexes; renewal count check (0 or 1) |

Member, copy and book IDs refer to other services and intentionally have no
foreign keys. Display values are snapshots so old loans remain readable when a
member profile or catalogue record changes.

## Fine Management — `fine_management`

| Table | Important columns | Constraints and indexes |
| --- | --- | --- |
| `fines` | `id UUID`, external `loan_id` and `member_id`, `amount NUMERIC(12,2)`, reason, payment status/date, timestamps | One fine per loan; indexed loan, member and payment status |

Amounts use `NUMERIC(12,2)`, not floating-point storage. Fine records refer to
loans and members by UUID because those records live in other databases.

## Reporting — `reporting`

| Table | Important columns | Constraints and indexes |
| --- | --- | --- |
| `report_requests` | `id UUID`, report name, requesting user ID, request time | Indexed report name |

The reporting service reads loan snapshots from Circulation and keeps a small
audit record for generated reports. It does not duplicate the catalogue or
loan write models.

All service tables have UTC `created_at` and `updated_at` timestamps where
records are mutable. The databases are initialized independently by their
service's Alembic migration.
