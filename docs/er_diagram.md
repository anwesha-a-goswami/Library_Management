# Library Management System — ER Diagram

These are separate database boundaries. Solid relationships are local
foreign-key relationships. Dotted relationships are UUID references owned by
another service and are checked with an API call.

```mermaid
erDiagram
    USERS ||--o| MEMBERS : "auth_membership database"
    AUTHORS ||--o{ BOOKS : writes
    CATEGORIES ||--o{ BOOKS : classifies
    BOOKS ||--|{ BOOK_COPIES : contains
    MEMBERS }o..o{ LOANS : "UUID reference"
    BOOK_COPIES }o..o{ LOANS : "UUID reference"
    LOANS }o..o| FINES : "UUID reference"

    USERS {
        uuid id PK
        string email UK
        string password_hash
        string full_name
        string role
        boolean is_active
    }
    MEMBERS {
        uuid id PK
        uuid user_id FK
        string membership_no UK
        int borrow_limit
        string status
    }
    AUTHORS {
        uuid id PK
        string name UK
        text bio
    }
    CATEGORIES {
        uuid id PK
        string name UK
    }
    BOOKS {
        uuid id PK
        string isbn UK
        string title
        uuid author_id FK
        uuid category_id FK
        boolean is_deleted
    }
    BOOK_COPIES {
        uuid id PK
        uuid book_id FK
        string barcode UK
        string status
        string shelf_location
    }
    LOANS {
        uuid id PK
        uuid member_id
        uuid copy_id
        uuid book_id
        datetime issued_on
        datetime due_on
        datetime returned_on
        int renewed_count
        string status
    }
    FINES {
        uuid id PK
        uuid loan_id UK
        uuid member_id
        decimal amount
        boolean is_paid
        datetime paid_on
    }
```

`report_requests` in the Reporting database stores report audit entries. The
reporting service obtains its live counts from Circulation rather than keeping
a second copy of the loans.
