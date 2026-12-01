# Library Management System — Service Class Diagram

```mermaid
classDiagram
    class User {
        UUID id
        string email
        string password_hash
        UserRole role
        bool is_active
    }
    class Member {
        UUID id
        UUID user_id
        string membership_no
        int borrow_limit
        MemberStatus status
    }
    class Book {
        UUID id
        string isbn
        string title
        UUID author_id
        UUID category_id
        bool is_deleted
    }
    class BookCopy {
        UUID id
        UUID book_id
        string barcode
        CopyStatus status
    }
    class Loan {
        UUID id
        UUID member_id
        UUID copy_id
        datetime issued_on
        datetime due_on
        datetime returned_on
        int renewed_count
        LoanStatus status
    }
    class Fine {
        UUID id
        UUID loan_id
        UUID member_id
        Decimal amount
        bool is_paid
    }
    class ReportRequest {
        UUID id
        string report_name
        UUID requested_by
        datetime requested_at
    }
    User "1" --> "0..1" Member : same database
    Book "1" --> "many" BookCopy : same database
    Member ..> Loan : membership UUID
    BookCopy ..> Loan : copy UUID
    Loan ..> Fine : loan UUID
```

The dotted class relationships cross service boundaries and therefore do not
create database foreign keys.
