// Harbor Platform — Payment Service
// Provider abstraction introduced by ADR-007 (provider adapter pattern).
// Every external payment vendor is integrated by implementing this interface in
// integrations/<vendor>/ and registering it in the ProviderRegistry.

using System;
using System.Collections.Generic;
using System.Threading;
using System.Threading.Tasks;

namespace Harbor.Payments
{
    /// <summary>
    /// Contract every payment provider adapter must implement.
    /// TransferService depends only on this interface, never on vendor SDKs.
    /// </summary>
    public interface IPaymentProvider
    {
        /// <summary>Stable provider key, e.g. "atlas". Stored on every transfer.</summary>
        string ProviderKey { get; }

        /// <summary>Capabilities the adapter declares; TransferService checks them before routing.</summary>
        ProviderCapabilities Capabilities { get; }

        /// <summary>Submit a transfer to the provider. Must forward the Harbor idempotency key when the provider supports one.</summary>
        Task<ProviderTransferResult> InitiateTransferAsync(ProviderTransferRequest request, CancellationToken ct);

        /// <summary>Fetch current provider-side state for a transfer.</summary>
        Task<ProviderTransferResult> GetTransferStatusAsync(string providerTransferId, CancellationToken ct);

        /// <summary>Cancel a transfer that has not settled. Adapters without cancellation must return Unsupported.</summary>
        Task<ProviderCancelResult> CancelTransferAsync(string providerTransferId, CancellationToken ct);

        /// <summary>List funding accounts / institutions available to the tenant at this provider.</summary>
        Task<IReadOnlyList<ProviderAccount>> ListAccountsAsync(string tenantId, CancellationToken ct);

        /// <summary>Translate a provider status string into the Harbor TransferStatus state machine.</summary>
        TransferStatus MapStatus(string providerStatus);
    }

    [Flags]
    public enum ProviderCapabilities
    {
        None = 0,
        Initiate = 1,
        StatusLookup = 2,
        Cancel = 4,
        Webhooks = 8,
        ProviderIdempotency = 16,
        MultiInstitution = 32,
    }

    public sealed record ProviderTransferRequest(
        string TenantId,
        string HarborTransferId,
        string IdempotencyKey,
        string SourceAccountId,
        string DestinationAccountId,
        decimal Amount,
        string Currency,
        string? Memo,
        string ExternalCustomerReference);

    public sealed record ProviderTransferResult(
        string ProviderTransferId,
        string ProviderStatus,
        TransferStatus MappedStatus,
        DateTimeOffset? EstimatedSettlement,
        string? FailureCode);

    public sealed record ProviderCancelResult(bool Accepted, bool Unsupported, string? Reason);

    public sealed record ProviderAccount(string AccountId, string InstitutionId, string InstitutionName, string Currency);
}
