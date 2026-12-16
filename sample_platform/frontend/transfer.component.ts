// Harbor Platform — transfer form component (framework-neutral view model)
// Shows provider-specific capabilities: the Cancel button is only rendered when the transfer is
// cancellable and the provider declares cancellation support.

import { Transfer, TransferApiError, TransferService } from './transfer.service';

export interface ProviderCapabilityFlags {
  providerKey: string;
  canCancel: boolean;
}

export class TransferComponent {
  transfer: Transfer | null = null;
  error: string | null = null;
  submitting = false;
  private pendingKey: string | null = null;

  constructor(private readonly api: TransferService, private readonly capabilities: ProviderCapabilityFlags[]) {}

  async submit(input: Parameters<TransferService['initiateTransfer']>[0]): Promise<void> {
    if (this.submitting) return; // double-click protection; server-side idempotency is the real guard
    this.submitting = true;
    this.pendingKey ??= crypto.randomUUID(); // reuse the key if the user retries after an error
    try {
      this.transfer = await this.api.initiateTransfer(input, this.pendingKey);
      this.pendingKey = null;
    } catch (e) {
      this.error = e instanceof TransferApiError ? e.message : 'Transfer could not be submitted';
    } finally {
      this.submitting = false;
    }
  }

  get canCancel(): boolean {
    if (!this.transfer) return false;
    const provider = this.capabilities.find((c) => c.providerKey === this.transfer!.providerKey);
    return !!provider?.canCancel && ['Pending', 'Processing'].includes(this.transfer.status);
  }

  async cancel(): Promise<void> {
    if (!this.transfer || !this.canCancel) return;
    await this.api.cancelTransfer(this.transfer.id);
    this.transfer = await this.api.getTransfer(this.transfer.id);
  }
}
