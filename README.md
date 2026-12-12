# 🛡️ AEGIS — Multi-Tenant FinTech Wallet, Double-Entry Ledger & Real-Time Fraud/Search Engine

![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-5.1-092E20?style=for-the-badge&logo=django&logoColor=white)
![DRF](https://img.shields.io/badge/DRF-3.15-A30000?style=for-the-badge&logo=django&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-7-DC382D?style=for-the-badge&logo=redis&logoColor=white)
![RabbitMQ](https://img.shields.io/badge/RabbitMQ-3.13-FF6600?style=for-the-badge&logo=rabbitmq&logoColor=white)
![Elasticsearch](https://img.shields.io/badge/Elasticsearch-8.15-005571?style=for-the-badge&logo=elasticsearch&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![Kubernetes](https://img.shields.io/badge/Kubernetes-Ready-326CE5?style=for-the-badge&logo=kubernetes&logoColor=white)

**AEGIS** is a production-grade **Modular Monolith** FinTech Core Banking, Double-Entry Accounting Ledger, and Real-Time Fraud/Analytics platform engineered for high concurrency, strict financial consistency, and zero-data-loss event-driven processing.

---

## 🏛️ High-Level System Architecture

```mermaid
flowchart LR
    Client([API Client / Locust]) --> NGINX[NGINX Gateway<br/>Rate Limit 50r/s]
    NGINX --> API[AEGIS Django 5 Modular Monolith<br/>Identity · Ledger · Transfers · Fraud · Search]

    API -->|SET NX EX + Lua ZSET| Redis[(Redis 7<br/>Locks · Velocity · Dedup)]
    API -->|ACID + SELECT FOR UPDATE| PG[(PostgreSQL 16<br/>Ledger + Outbox)]

    PG -->|FOR UPDATE SKIP LOCKED| Relay[Outbox Relay Worker]
    Relay -->|Publisher Confirms| RMQ[[RabbitMQ 3.13<br/>Topic + DLX/DLQ]]
    RMQ -->|Manual ACK/NACK/Reject| Indexer[Search Indexer Worker]
    Indexer -->|Idempotent Upsert| ES[(Elasticsearch 8.15<br/>Search & Aggregations)]

    API -->|/metrics| Prom[Prometheus] --> Graf[Grafana Dashboards]
```

---

## ⚙️ The 6 Core FinTech Engineering Pillars

1. **Immutable Double-Entry Accounting Ledger (`src/modules/ledger/`):**
   - Zero un-audited balance mutations. Every movement creates an immutable `JournalEntry` containing balanced `DEBIT` and `CREDIT` `LedgerPosting` rows.
   - Enforces the Golden Accounting Invariant ($\sum \text{Debits} == \sum \text{Credits}$) in both the service layer and PostgreSQL `CheckConstraint`s (`amount > 0`, non-negative `USER_WALLET` balances).
2. **Transactional Outbox Pattern (`src/shared_kernel/outbox/` & `src/outbox_worker.py`):**
   - Eliminates the Dual-Write problem between PostgreSQL and RabbitMQ by inserting `OutboxEvent` rows inside the exact same `transaction.atomic()` block as ledger updates.
   - Standalone workers poll using PostgreSQL `SELECT ... FOR UPDATE SKIP LOCKED` for lock-free horizontal scaling.
3. **Production RabbitMQ Reliability & DLQ Architecture (`src/shared_kernel/messaging/`):**
   - Publisher Confirms (`confirm_delivery()`), persistent messages (`delivery_mode=2`), manual `basic_ack`, single-retry `basic_nack(requeue=True)` for first transient failures, and immediate `basic_reject(requeue=False)` routing to `aegis.dlx` / `aegis.search.indexer.dlq` for redelivered or permanent errors.
   - 24-hour Redis `event_id` deduplication inside `SearchEventHandler`.
4. **Deadlock-Free Multi-Account Concurrency Control (`src/modules/transfers/`):**
   - Prevents AB-BA PostgreSQL deadlocks during simultaneous bidirectional (`A→B` & `B→A`) transfers via **Deterministic UUID Lock Ordering** (`SELECT ... FOR UPDATE ... ORDER BY id`) combined with **Redis Distributed Idempotency Locks** (`SET NX EX` + atomic Lua release).
5. **Real-Time Fraud & Sliding-Window Velocity Engine (`src/modules/fraud_engine/`):**
   - Pluggable `FraudRule` `Protocol` pipeline combining `SingleTransactionLimitRule` and an atomic Redis Lua `SlidingWindowVelocityRule` (`ZREMRANGEBYSCORE` + `ZCARD` + `ZADD`) with microsecond precision.
6. **Elasticsearch Search, Aggregations & AST Architecture Enforcement (`src/modules/search_analytics/`):**
   - Sub-15ms fuzzy multi-match search (`fuzziness='AUTO'`), `scaled_float` currency aggregations, and static **AST Boundary Tests** (`tests/architecture/test_module_boundaries.py`) proving zero cross-module model/view coupling.

---

## 🔗 Core REST API Endpoints

Interactive OpenAPI 3.0 Swagger documentation is available at **`http://localhost:8000/api/docs/`**.

| Module | Method & Path | Description |
| :--- | :--- | :--- |
| **Identity** | `POST /api/v1/identity/register/` | Onboard new multi-tenant Organization + Owner + JWT tokens |
| **Identity** | `POST /api/v1/identity/login/` | Authenticate user & issue JWT access/refresh pair |
| **Identity** | `POST /api/v1/identity/logout/` | Blacklist refresh token & write `AuditLog` |
| **Identity** | `GET /api/v1/identity/me/` | Inspect current user & tenant organization |
| **Identity** | `GET /api/v1/identity/audit-logs/` | Tenant-scoped compliance audit trail |
| **Ledger** | `GET, POST /api/v1/ledger/wallets/` | List or create multi-currency wallet accounts |
| **Ledger** | `GET /api/v1/ledger/wallets/{id}/balance/` | Redis-cached wallet balance & optimistic version |
| **Ledger** | `POST /api/v1/ledger/wallets/{id}/fund/` | Fund wallet via double-entry `INITIAL_FUNDING` journal |
| **Ledger** | `GET /api/v1/ledger/wallets/{id}/statement/` | Paginated immutable `LedgerPosting` history |
| **Ledger** | `GET /api/v1/ledger/trial-balance/` | Verify $\sum \text{Debits} == \sum \text{Credits}$ & zero-sum invariant |
| **Transfers** | `GET, POST /api/v1/transfers/` | Execute idempotent, fraud-checked P2P transfer (`Idempotency-Key`) |
| **Transfers** | `POST /api/v1/transfers/{id}/reverse/` | Reverse settled transfer with compensating journal entries |
| **Analytics** | `GET /api/v1/analytics/transactions/search/` | Elasticsearch fuzzy search + bucket/metric aggregations |
| **Analytics** | `GET /api/v1/analytics/transactions/summary/` | Zero-hit aggregation summary & high-risk count |

---

## 🚀 Quick Start (Docker Compose)

1. **Create your `.env` file from `.env.example`:**
   ```powershell
   Copy-Item .env.example .env
   ```
2. **Boot the entire 11-container stack:**
   ```bash
   docker compose up --build -d
   ```
3. **Access the services:**
   - **API via NGINX Gateway:** `http://localhost/health/`
   - **Swagger UI:** `http://localhost:8000/api/docs/`
   - **RabbitMQ Management:** `http://localhost:15672` (`aegis_mq` / `aegis_mq_secret`)
   - **Grafana Dashboard:** `http://localhost:3000` (`admin` / `aegis_grafana_admin`)
   - **Prometheus:** `http://localhost:9090`

---

## 🧪 Multi-Layered Test Suite

Run tests from inside `src/` (with local infrastructure running or via Docker):

```bash
# 1. AST Architecture Boundary Enforcement
pytest ../tests/architecture -v

# 2. Fast Isolated Unit Tests (Zero external I/O)
pytest ../tests/unit -v

# 3. Real PostgreSQL, Redis, Outbox & E2E API Integration Tests
pytest ../tests/integration -v

# 4. Multi-Threaded AB-BA Deadlock & Idempotency Race Condition Tests
pytest ../tests/concurrency -v

# 5. Locust High-Concurrency Load Test (from repo root)
locust -f tests/performance/locustfile.py --host=http://localhost
```

---

## ☸️ Kubernetes Deployment

All cloud-native manifests—including `Namespace`, `ConfigMap`, `Secret`, infrastructure `StatefulSet`s, `aegis-api` + `aegis-outbox-worker` + `aegis-indexer-worker` `Deployment`s, `HorizontalPodAutoscaler` (`autoscaling/v2`), and `Ingress`—are located in `k8s/`:

```bash
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/configmap.yaml
kubectl apply -f k8s/secrets.yaml
kubectl apply -f k8s/infrastructure/
kubectl apply -f k8s/app/
kubectl apply -f k8s/ingress.yaml
```

---

## 📚 Architectural Blueprints

- [Database ERD & Accounting Invariants](docs/architecture/database-erd.md)
- [Transactional Outbox & RabbitMQ Event Contracts](docs/architecture/outbox-and-event-contracts.md)

---

*Engineered by **Mohamad Abbasi** — Python Backend Engineer (Django & FastAPI).*