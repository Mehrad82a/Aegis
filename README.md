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

**AEGIS** is a production-grade **Modular Monolith** FinTech Core Banking, Double-Entry Ledger, and Real-Time Fraud/Analytics platform engineered for high concurrency, strict financial consistency, and zero-data-loss asynchronous event processing.

---

## 🏗️ Core Engineering Pillars

1. **Immutable Double-Entry Accounting Ledger (`modules/ledger/`):**
   - Zero in-place balance mutations without a cryptographic/immutable audit trail.
   - Enforces the Golden Accounting Invariant ($\sum \text{Debits} == \sum \text{Credits}$) across every `JournalEntry` and `LedgerPosting` pair.
2. **Transactional Outbox Pattern (`shared_kernel/outbox/`):**
   - Eliminates the dual-write problem between PostgreSQL and RabbitMQ.
   - Polls pending domain events using PostgreSQL `SELECT ... FOR UPDATE SKIP LOCKED` for lock-free horizontal worker scaling.
3. **Production RabbitMQ Reliability & DLQ Architecture (`shared_kernel/messaging/`):**
   - Broker-level Dead-Letter Exchanges (`aegis.dlx`) and Dead-Letter Queues (`aegis.search.indexer.dlq`).
   - Publisher Confirms (`confirm_delivery`), persistent messages (`delivery_mode=2`), manual ACK/NACK retry cycles, and Redis `event_id` consumer deduplication.
4. **Deadlock-Free Multi-Account Concurrency Control (`modules/transfers/`):**
   - Prevents AB-BA PostgreSQL deadlocks during simultaneous bidirectional transfers via **Deterministic UUID Lock Ordering** (`SELECT ... FOR UPDATE`) paired with **Redis Distributed Idempotency Locks** (Lua-scripted safe release).
5. **Real-Time Fraud & Velocity Engine (`modules/fraud_engine/`):**
   - Pluggable rule evaluation engine utilizing **Redis Sorted Sets (`ZADD`, `ZREMRANGEBYSCORE`, `ZCARD`)** for microsecond-precision sliding-window velocity checks.
6. **Elasticsearch Real-Time Search & Financial Aggregations (`modules/search_analytics/`):**
   - Event-driven transaction indexing supporting fuzzy full-text search, multi-criteria filtering, and sub-15ms financial bucket/metric aggregations.
   - Enforced modular isolation via **AST Architecture Boundary Tests**.

---

## 📂 Repository Architecture

```text
aegis/
├── docs/architecture/          # Mermaid ERDs & Outbox/Event Contracts
├── k8s/                        # Kubernetes Manifests & HPA
├── monitoring/                 # Prometheus & Grafana Observability Stack
├── scripts/                    # NGINX, Postgres (.sql) & RabbitMQ Definitions
├── src/
│   ├── config/                 # Django 5 Core Configuration
│   ├── shared_kernel/          # Money Value Object, Redis Locks, Outbox & RabbitMQ Engine
│   └── modules/                # Isolated Domain Modules (Identity, Ledger, Transfers, Fraud, Search)
└── tests/                      # AST Architecture, Unit, Integration, Concurrency & Locust Load Tests