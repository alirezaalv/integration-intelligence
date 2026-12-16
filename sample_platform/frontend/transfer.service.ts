// Harbor Platform — web client transfer API service
// Calls payment-service /v1/transfers. Generates one Idempotency-Key per user action so retries
// after network errors never create a second transfer.

export type TransferStatus = 'Pending' | 'Processing' | 'Completed' | 'Failed' | 'Cancelled' | 'Returned';

export interface Transfer {
  id: string;
  customerId: string;
  providerKey: string;
  amount: number;
  currency: string;
  status: TransferStatus;
  createdAt: string;
  updatedAt: string;
}

export interface InitiateTransferInput {
  customerId: string;
  providerKey: string;
  sourceAccountId: string;
  destinationAccountId: string;
  amount: number;
  currency: string;
  memo?: string;
}

export class TransferApiError extends Error {
  constructor(public readonly status: number, public readonly type: string, message: string) {
    super(message);
  }
}

export class TransferService {
  constructor(private readonly baseUrl: string, private readonly getToken: () => Promise<string>) {}

  async initiateTransfer(input: InitiateTransferInput, idempotencyKey: string = crypto.randomUUID()): Promise<Transfer> {
    return this.request<Transfer>('POST', '/v1/transfers', input, { 'Idempotency-Key': idempotencyKey });
  }

  getTransfer(id: string): Promise<Transfer> {
    return this.request<Transfer>('GET', `/v1/transfers/${encodeURIComponent(id)}`);
  }

  cancelTransfer(id: string): Promise<void> {
    return this.request<void>('POST', `/v1/transfers/${encodeURIComponent(id)}/cancel`);
  }

  /** Poll until a terminal state; the UI also listens for in-app notifications. */
  async waitForTerminal(id: string, intervalMs = 3000, maxAttempts = 20): Promise<Transfer> {
    for (let i = 0; i < maxAttempts; i++) {
      const t = await this.getTransfer(id);
      if (['Completed', 'Failed', 'Cancelled', 'Returned'].includes(t.status)) return t;
      await new Promise((r) => setTimeout(r, intervalMs));
    }
    return this.getTransfer(id);
  }

  private async request<T>(method: string, path: string, body?: unknown, headers: Record<string, string> = {}): Promise<T> {
    const res = await fetch(`${this.baseUrl}${path}`, {
      method,
      headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${await this.getToken()}`, ...headers },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    if (!res.ok) {
      const problem = await res.json().catch(() => ({}));
      throw new TransferApiError(res.status, problem.type ?? 'about:blank', problem.title ?? res.statusText);
    }
    return (res.status === 204 ? undefined : await res.json()) as T;
  }
}
