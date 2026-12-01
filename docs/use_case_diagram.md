# Library Management System — Use Cases

```mermaid
flowchart LR
    Visitor([Visitor])
    Member([Member])
    Librarian([Librarian])
    Auth[Register, login, change password]
    Profile[View and update own profile]
    Search[Search catalogue and check availability]
    LoanSelf[View own loans and renew once]
    FineSelf[View own fines]
    ManageMembers[Filter, deactivate, reactivate and set limits]
    ManageBooks[Create, update, delete books and add copies]
    IssueReturn[Issue copies and record returns]
    PayFine[Record fine payment]
    Reports[View most-borrowed and member activity reports]

    Visitor --> Auth
    Member --> Auth
    Member --> Profile
    Member --> Search
    Member --> LoanSelf
    Member --> FineSelf
    Librarian --> Auth
    Librarian --> Search
    Librarian --> ManageMembers
    Librarian --> ManageBooks
    Librarian --> IssueReturn
    Librarian --> PayFine
    Librarian --> Reports
```

Reservations, notifications and CSV exports are stretch goals and are not
implemented.
