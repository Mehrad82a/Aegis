import random
import uuid
from locust import HttpUser, between, task


class AegisFintechUser(HttpUser):
    """
    Simulates concurrent multi-tenant FinTech operations against AEGIS:
    1. Tenant onboarding + creating & funding 2 wallets on startup.
    2. High-frequency idempotent P2P transfers.
    3. Redis-cached balance lookups.
    4. Elasticsearch fuzzy search & financial summary queries.
    5. Live Trial Balance invariant checks (is_balanced == True).
    """

    wait_time = between(0.2, 1.0)

    def on_start(self) -> None:
        uid = uuid.uuid4().hex[:8]
        reg_res = self.client.post(
            '/api/v1/identity/register/',
            json={
                'organization_name': f'LoadTest Org {uid}',
                'organization_slug': f'load-{uid}',
                'email': f'load-{uid}@aegis.io',
                'full_name': f'Load Tester {uid}',
                'password': 'LoadTestPassword123!',
            },
            name='/api/v1/identity/register/',
        )
        if reg_res.status_code != 201:
            return

        self.token = reg_res.json()['tokens']['access']
        self.headers = {'Authorization': f'Bearer {self.token}'}

        w1_res = self.client.post(
            '/api/v1/ledger/wallets/',
            json={'name': 'Load Sender Wallet', 'currency': 'USD'},
            headers=self.headers,
            name='/api/v1/ledger/wallets/ [create]',
        )
        w2_res = self.client.post(
            '/api/v1/ledger/wallets/',
            json={'name': 'Load Receiver Wallet', 'currency': 'USD'},
            headers=self.headers,
            name='/api/v1/ledger/wallets/ [create]',
        )
        self.sender_wallet_id = w1_res.json()['id']
        self.receiver_wallet_id = w2_res.json()['id']

        self.client.post(
            f'/api/v1/ledger/wallets/{self.sender_wallet_id}/fund/',
            json={
                'amount': '1000000.0000',
                'reference_code': f'LOAD-FUND-{uid}',
            },
            headers=self.headers,
            name='/api/v1/ledger/wallets/{id}/fund/',
        )

    @task(5)
    def execute_transfer(self) -> None:
        if not hasattr(self, 'headers'):
            return
        amount = f'{random.uniform(1.0, 25.0):.4f}'
        headers = {
            **self.headers,
            'Idempotency-Key': f'locust-tx-{uuid.uuid4()}',
        }
        with self.client.post(
            '/api/v1/transfers/',
            json={
                'sender_wallet_id': self.sender_wallet_id,
                'receiver_wallet_id': self.receiver_wallet_id,
                'amount': amount,
                'currency': 'USD',
                'description': 'Locust high-concurrency transfer',
            },
            headers=headers,
            name='/api/v1/transfers/',
            catch_response=True,
        ) as response:
            if response.status_code in (201, 429):
                response.success()

    @task(2)
    def check_wallet_balance(self) -> None:
        if not hasattr(self, 'headers'):
            return
        self.client.get(
            f'/api/v1/ledger/wallets/{self.sender_wallet_id}/balance/',
            headers=self.headers,
            name='/api/v1/ledger/wallets/{id}/balance/',
        )

    @task(2)
    def search_transactions(self) -> None:
        if not hasattr(self, 'headers'):
            return
        self.client.get(
            '/api/v1/analytics/transactions/search/?currency=USD',
            headers=self.headers,
            name='/api/v1/analytics/transactions/search/',
        )

    @task(1)
    def verify_trial_balance(self) -> None:
        if not hasattr(self, 'headers'):
            return
        with self.client.get(
            '/api/v1/ledger/trial-balance/?currency=USD',
            headers=self.headers,
            name='/api/v1/ledger/trial-balance/',
            catch_response=True,
        ) as response:
            if response.status_code == 200 and response.json().get('is_balanced') is True:
                response.success()
            else:
                response.failure('Double-entry trial balance invariant failed!')