# 📡 AEGIS — Transactional Outbox & RabbitMQ Event Contracts

To guarantee **Zero-Data-Loss Event Delivery** between PostgreSQL 16, RabbitMQ 3.13, and Elasticsearch 8.15, **AEGIS** implements the **Transactional Outbox Pattern** combined with **Broker-Level Dead-Letter Queues (`p09` Topology)** and **Redis Consumer Deduplication**.

---

## 🔄 End-to-End Event Lifecycle Flow

```mermaid
sequenceDiagram
    autonumber
    participant Client as API Client
    participant API as TransferService (Django)
    participant Redis as Redis 7 (Locks & Velocity)
    participant PG as PostgreSQL 16
    participant Relay as Outbox Relay Worker
    participant RMQ as RabbitMQ 3.13 (aegis.events)
    participant Indexer as Search Indexer Worker
    participant ES as Elasticsearch 8.15

    Client->>API: POST /api/v1/transfers/ (Idempotency-Key)
    API->>Redis: Acquire Distributed Lock (SET NX EX)
    API->>Redis: Evaluate Sliding-Window Fraud Rules (ZADD / ZCARD)
    API->>PG: BEGIN TRANSACTION
    API->>PG: SELECT WalletAccounts FOR UPDATE (Sorted UUID Order)
    API->>PG: INSERT JournalEntry + 2 LedgerPostings (Debit & Credit)
    API->>PG: UPDATE WalletAccounts (cached_balance, optimistic_version + 1)
    API->>PG: INSERT TransferRequest (status='SETTLED')
    API->>PG: INSERT OutboxEvent (status='PENDING', event_type='transfer.settled')
    API->>PG: COMMIT TRANSACTION
    API->>Redis: Safe Lua Lock Release
    API-->>Client: 201 Created (Transfer Settled)

    loop Every 1.0s (Horizontal Worker Safe)
        Relay->>PG: SELECT * FROM outbox_event WHERE status='PENDING' FOR UPDATE SKIP LOCKED
        Relay->>RMQ: basic_publish (confirm_delivery=True, delivery_mode=2)
        RMQ-->>Relay: Broker Publisher Confirm (ACK)
        Relay->>PG: UPDATE outbox_event SET status='PROCESSED'
    end

    RMQ->>Indexer: Deliver Envelope (aegis.search.indexer.queue)
    Indexer->>Redis: Check event_id Deduplication Key
    Indexer->>ES: Index Document into aegis_transactions_v1 (doc_id=transfer_id)
    Indexer->>Redis: Mark event_id Processed (TTL 86400s)
    Indexer-->>RMQ: basic_ack
```

---

## 📦 Standard Event Envelope Schema (`v1`)

All events stored in `outbox_event.payload` and published to the `aegis.events` Topic Exchange conform to this immutable JSON envelope:

```json
{
  "event_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "event_type": "transfer.settled",
  "event_version": 1,
  "occurred_at": "2026-12-08T15:30:00.123456Z",
  "producer": "aegis.transfers",
  "aggregate_type": "TRANSFER",
  "aggregate_id": "3f9a1c2e-8b4d-4e7a-9c1b-5d6e7f8a9b0c",
  "data": {
    "transfer_id": "3f9a1c2e-8b4d-4e7a-9c1b-5d6e7f8a9b0c",
    "organization_id": "11111111-2222-3333-4444-555555555555",
    "initiator_user_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
    "idempotency_key": "idem-tx-2026-00001",
    "journal_entry_id": "7c8d9e0f-1a2b-3c4d-5e6f-7a8b9c0d1e2f",
    "reference_code": "TRX-20261208-9F8A7B",
    "sender_wallet_id": "22222222-3333-4444-5555-666666666666",
    "sender_account_number": "AEG-USD-100001",
    "receiver_wallet_id": "77777777-8888-9999-aaaa-bbbbbbbbbbbb",
    "receiver_account_number": "AEG-USD-100002",
    "amount": "1250.5000",
    "currency": "USD",
    "status": "SETTLED",
    "failure_reason": "",
    "fraud_risk_score": 10,
    "description": "Invoice settlement #INV-2049",
    "created_at": "2026-12-08T15:30:00.100000Z"
  }
}
```

---

## 🛑 RabbitMQ Reliability & Dead-Letter Policy (`p09` Architecture)

| Component | Name | Type / Behavior |
| :--- | :--- | :--- |
| **Main Exchange** | `aegis.events` | `topic` (`durable=True`) |
| **Dead-Letter Exchange** | `aegis.dlx` | `direct` (`durable=True`) |
| **Main Queue** | `aegis.search.indexer.queue` | Bound to `aegis.events` with routing key `transfer.*` |
| **Dead-Letter Queue** | `aegis.search.indexer.dlq` | Bound to `aegis.dlx` with routing key `aegis.search.indexer.dlq` |
| **1st Transient Error** | `TransientProcessingError` (`redelivered=False`) | `basic_nack(requeue=True)` — allows one immediate retry |
| **2nd Transient Error** | `TransientProcessingError` (`redelivered=True`) | `basic_reject(requeue=False)` — routes to `aegis.search.indexer.dlq` |
| **Permanent / Schema Error** | `PermanentProcessingError` / `InvalidEventError` | `basic_reject(requeue=False)` — routes immediately to `aegis.search.indexer.dlq` |