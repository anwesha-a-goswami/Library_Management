# Microservice Architecture

```mermaid
flowchart LR
    Client[Swagger / API client] --> Gateway[API Gateway :8000]
    Gateway --> Auth[Auth & Membership :8001]
    Gateway --> Catalogue[Catalogue :8002]
    Gateway --> Circulation[Circulation :8003]
    Gateway --> Fines[Fine Management :8004]
    Gateway --> Reports[Reporting :8005]

    Auth --> AuthDB[(auth_membership DB)]
    Catalogue --> CatalogueDB[(catalogue DB)]
    Circulation --> CirculationDB[(circulation DB)]
    Fines --> FineDB[(fine_management DB)]
    Reports --> ReportingDB[(reporting DB)]

    Circulation -->|member status and limit| Auth
    Circulation -->|copy availability| Catalogue
    Circulation -->|fine threshold and late fee| Fines
    Reports -->|loan snapshots| Circulation
```

The Gateway forwards client paths without changing their JSON bodies. It is
the only URL a normal client needs. Every service also exposes its own
`/docs`, `/openapi.json` and `/health` when run directly.

## Service responsibilities

- **Auth & Membership** stores login credentials, roles, member profiles,
  borrowing limits and membership status. Registration only creates members.
- **Catalogue** stores authors, categories, books, soft-delete flags and copy
  status. Its write routes require the librarian role.
- **Circulation** owns loan records and borrowing rules. It calls Membership
  to check status/limits, Catalogue to atomically change copy status, and Fine
  Management to check dues or record a calculated late fee.
- **Fine Management** owns money amounts and payments. The amount is
  `overdue days × FINE_PER_DAY`, stored as `NUMERIC(12,2)`.
- **Reporting** records report access and calculates most-borrowed titles and
  member activity from Circulation's loan snapshots.

The internal endpoints use the shared `X-Internal-Key` secret. The Gateway
blocks paths beginning with `/internal/`. Keep service ports private outside
local development.

## Known trade-off

The services use ordinary HTTP calls and each service commits its own database
transaction. This keeps the training project easy to follow, but there is no
distributed transaction coordinator. Catalogue copy status is changed
conditionally so two concurrent issues cannot both claim an available copy.
For a larger system, reliable retries and an outbox/event queue would be the
next step; those are outside this beginner implementation.
