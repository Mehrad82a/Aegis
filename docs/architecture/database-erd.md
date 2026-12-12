# 🗄️ AEGIS — Modular Monolith Database ERD & Invariants

**AEGIS** enforces strict **Domain-Driven Design (DDD)** module isolation inside a single PostgreSQL 16 database:
1. **Intra-Module Relationships:** Use strict database Foreign Keys (`FOREIGN KEY ... ON DELETE PROTECT`).
2. **Cross-Module References:** Use logical UUID identifiers (`organization_id`, `sender_wallet_id`, `journal_entry_id`) coupled with **Point-in-Time Snapshot Fields** to eliminate tight coupling across domain boundaries.

---

## 📊 Complete Entity-Relationship Diagram (Mermaid)

```mermaid
erDiagram
    %% ========================================================================
    %% MODULE 1: IDENTITY (identity_*)
    %% ========================================================================
    IDENTITY_ORGANIZATION {
        uuid id PK
        varchar(150) name
        varchar(64) slug UK
        varchar(32) tier "STANDARD | ENTERPRISE | VIP"
        boolean is_active
        timestamptz created_at
    }

    IDENTITY_USER {
        uuid id PK
        uuid organization_id FK
        varchar(255) email UK
        varchar(150) full_name
        varchar(32) role "OWNER | ADMIN | MEMBER | AUDITOR"
        boolean is_active
        boolean is_staff
        timestamptz created_at
    }

    IDENTITY_AUDIT_LOG {
        uuid id PK
        uuid organization_id
        uuid actor_user_id
        varchar(64) action
        varchar(64) target_type
        varchar(64) target_id
        jsonb metadata
        varchar(45) ip_address
        timestamptz created_at
    }

    IDENTITY_ORGANIZATION ||--o{ IDENTITY_USER : "employs"
    IDENTITY_ORGANIZATION ||--o{ IDENTITY_AUDIT_LOG : "records"

    %% ========================================================================
    %% MODULE 2: DOUBLE-ENTRY LEDGER (ledger_*)
    %% ========================================================================
    LEDGER_WALLET_ACCOUNT {
        uuid id PK
        uuid organization_id "Logical UUID -> identity_organization"
        uuid owner_user_id "Logical UUID -> identity_user (nullable for SYSTEM)"
        varchar(32) account_number UK
        varchar(64) name
        varchar(16) account_type "ASSET_VAULT | USER_WALLET | REVENUE_FEE"
        varchar(3) currency "USD | EUR | GBP"
        numeric(20_4) cached_balance "Updated atomically with postings"
        integer optimistic_version "Concurrency version counter"
        varchar(16) status "ACTIVE | FROZEN | CLOSED"
        timestamptz created_at
        timestamptz updated_at
    }

    LEDGER_JOURNAL_ENTRY {
        uuid id PK
        uuid organization_id "Logical UUID"
        varchar(64) reference_code UK "Idempotency / trace key"
        varchar(32) entry_type "INITIAL_FUNDING | P2P_TRANSFER | REVERSAL"
        varchar(3) currency "USD | EUR | GBP"
        varchar(255) description
        boolean is_immutable "Always TRUE"
        timestamptz posted_at
    }

    LEDGER_POSTING {
        uuid id PK
        uuid journal_entry_id FK
        uuid wallet_account_id FK
        varchar(8) direction "DEBIT | CREDIT"
        numeric(20_4) amount "CHECK (amount > 0)"
        numeric(20_4) running_balance_snapshot
        timestamptz created_at
    }

    LEDGER_JOURNAL_ENTRY ||--|{ LEDGER_POSTING : "contains balanced pairs"
    LEDGER_WALLET_ACCOUNT ||--o{ LEDGER_POSTING : "accrues"

    %% ========================================================================
    %% MODULE 3: TRANSFERS (transfers_*)
    %% ========================================================================
    TRANSFERS_TRANSFER_REQUEST {
        uuid id PK
        uuid organization_id "Logical UUID"
        uuid initiator_user_id "Logical UUID"
        varchar(64) idempotency_key UK
        uuid sender_wallet_id "Logical UUID -> ledger_wallet_account"
        uuid receiver_wallet_id "Logical UUID -> ledger_wallet_account"
        varchar(32) sender_account_number_snapshot
        varchar(32) receiver_account_number_snapshot
        numeric(20_4) amount "CHECK (amount > 0)"
        varchar(3) currency
        varchar(16) status "INITIATED | SETTLED | REJECTED | REVERSED"
        varchar(64) failure_reason
        integer fraud_risk_score
        uuid journal_entry_id "Logical UUID -> ledger_journal_entry (nullable)"
        varchar(255) description
        timestamptz created_at
        timestamptz updated_at
    }

    %% ========================================================================
    %% SHARED KERNEL: TRANSACTIONAL OUTBOX (outbox_*)
    %% ========================================================================
    OUTBOX_EVENT {
        uuid id PK
        uuid event_id UK
        varchar(64) aggregate_type "TRANSFER | LEDGER"
        varchar(64) aggregate_id
        varchar(64) event_type "transfer.settled | transfer.rejected"
        varchar(64) routing_key
        jsonb payload
        varchar(16) status "PENDING | PROCESSED | FAILED"
        integer retry_count
        text last_error
        timestamptz created_at
        timestamptz processed_at
    }
```