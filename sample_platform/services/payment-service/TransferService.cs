// Harbor Platform — Payment Service
// Provider-agnostic transfer orchestration. Owns the transfer record and state machine,
// delegates vendor calls to IPaymentProvider adapters, and publishes TransferStatusChanged
// events consumed by notification-service.

using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using Harbor.Identity;

namespace Harbor.Payments
{
    public sealed record Transfer(
        string Id, string TenantId, string CustomerId, string ProviderKey, string? ProviderTransferId,
        decimal Amount, string Currency, TransferStatus Status, DateTimeOffset CreatedAt, DateTimeOffset UpdatedAt);

    public sealed record TransferStatusChanged(
        string TenantId, string TransferId, string CustomerId, TransferStatus From, TransferStatus To, DateTimeOffset OccurredAt);

    public interface ITransferRepository
    {
        Task<Transfer?> GetAsync(string tenantId, string transferId, CancellationToken ct);
        Task SaveAsync(Transfer transfer, CancellationToken ct);
        Task<IReadOnlyList<Transfer>> ListAsync(string tenantId, string customerId, int limit, string? cursor, CancellationToken ct);
    }

    public interface IEventPublisher
    {
        Task PublishAsync<T>(string topic, T evt, CancellationToken ct);
    }

    public sealed class ProviderRegistry
    {
        private readonly Dictionary<string, IPaymentProvider> _providers;
        public ProviderRegistry(IEnumerable<IPaymentProvider> providers) =>
            _providers = providers.ToDictionary(p => p.ProviderKey);
        public IPaymentProvider Resolve(string providerKey) =>
            _providers.TryGetValue(providerKey, out var p) ? p : throw new KeyNotFoundException(providerKey);
    }

    public sealed class TransferService
    {
        public const string StatusTopic = "payments.transfer.status-changed";
        private readonly ProviderRegistry _registry;
        private readonly ITransferRepository _repo;
        private readonly IdempotencyService _idempotency;
        private readonly IEventPublisher _events;
        private readonly IdentityService _identity;

        public TransferService(ProviderRegistry registry, ITransferRepository repo, IdempotencyService idempotency,
            IEventPublisher events, IdentityService identity)
        {
            _registry = registry; _repo = repo; _idempotency = idempotency; _events = events; _identity = identity;
        }

        public Task<Transfer> InitiateTransferAsync(TenantContext tenant, InitiateTransferCommand cmd, string idempotencyKey, CancellationToken ct) =>
            _idempotency.ExecuteOnceAsync(tenant.TenantId, idempotencyKey, cmd.ToCanonicalJson(), async token =>
            {
                var provider = _registry.Resolve(cmd.ProviderKey);
                var externalRef = await _identity.GetExternalReferenceAsync(tenant.TenantId, cmd.CustomerId, provider.ProviderKey, token);
                var transfer = new Transfer(Guid.NewGuid().ToString("N"), tenant.TenantId, cmd.CustomerId, provider.ProviderKey,
                    null, cmd.Amount, cmd.Currency, TransferStatus.Pending, DateTimeOffset.UtcNow, DateTimeOffset.UtcNow);
                await _repo.SaveAsync(transfer, token);

                var providerKey = provider.Capabilities.HasFlag(ProviderCapabilities.ProviderIdempotency)
                    ? IdempotencyService.DeriveProviderKey(tenant.TenantId, idempotencyKey)
                    : idempotencyKey; // adapter must still avoid blind retries when the vendor cannot dedupe

                var result = await provider.InitiateTransferAsync(new ProviderTransferRequest(tenant.TenantId, transfer.Id,
                    providerKey, cmd.SourceAccountId, cmd.DestinationAccountId, cmd.Amount, cmd.Currency, cmd.Memo, externalRef), token);
                return await ApplyStatusAsync(transfer with { ProviderTransferId = result.ProviderTransferId }, result.MappedStatus, token);
            }, Serialize, Deserialize, ct);

        public async Task<Transfer> GetTransferAsync(TenantContext tenant, string transferId, CancellationToken ct)
        {
            var transfer = await _repo.GetAsync(tenant.TenantId, transferId, ct) ?? throw new KeyNotFoundException(transferId);
            if (TransferStateMachine.IsTerminal(transfer.Status) || transfer.ProviderTransferId is null) return transfer;
            var provider = _registry.Resolve(transfer.ProviderKey);
            var result = await provider.GetTransferStatusAsync(transfer.ProviderTransferId, ct);
            return await ApplyStatusAsync(transfer, result.MappedStatus, ct);
        }

        public async Task<CancelOutcome> CancelTransferAsync(TenantContext tenant, string transferId, CancellationToken ct)
        {
            var transfer = await _repo.GetAsync(tenant.TenantId, transferId, ct) ?? throw new KeyNotFoundException(transferId);
            if (!TransferStateMachine.IsCancellable(transfer.Status)) return CancelOutcome.NotCancellable;
            var provider = _registry.Resolve(transfer.ProviderKey);
            if (!provider.Capabilities.HasFlag(ProviderCapabilities.Cancel)) return CancelOutcome.ProviderUnsupported;
            var result = await provider.CancelTransferAsync(transfer.ProviderTransferId!, ct);
            if (result.Unsupported) return CancelOutcome.ProviderUnsupported;
            if (!result.Accepted) return CancelOutcome.Rejected;
            await ApplyStatusAsync(transfer, TransferStatus.Cancelled, ct);
            return CancelOutcome.Cancelled;
        }

        /// <summary>Single entry point for state changes (API polling, webhooks, cancellation).</summary>
        public async Task<Transfer> ApplyStatusAsync(Transfer transfer, TransferStatus next, CancellationToken ct)
        {
            if (!TransferStateMachine.CanTransition(transfer.Status, next)) return transfer; // out-of-order event
            if (transfer.Status == next) return transfer;
            var updated = transfer with { Status = next, UpdatedAt = DateTimeOffset.UtcNow };
            await _repo.SaveAsync(updated, ct);
            await _events.PublishAsync(StatusTopic, new TransferStatusChanged(updated.TenantId, updated.Id, updated.CustomerId,
                transfer.Status, next, updated.UpdatedAt), ct);
            return updated;
        }

        private static string Serialize(Transfer t) => System.Text.Json.JsonSerializer.Serialize(t);
        private static Transfer Deserialize(string s) => System.Text.Json.JsonSerializer.Deserialize<Transfer>(s)!;
    }

    public enum CancelOutcome { Cancelled, NotCancellable, ProviderUnsupported, Rejected }

    public sealed record InitiateTransferCommand(string CustomerId, string ProviderKey, string SourceAccountId,
        string DestinationAccountId, decimal Amount, string Currency, string? Memo)
    {
        public string ToCanonicalJson() => System.Text.Json.JsonSerializer.Serialize(this);
    }
}
