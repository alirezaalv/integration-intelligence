// Harbor Platform — Payment Service
// Internal duplicate-request protection introduced after INC-2025-014 (duplicate payments).
// Implements standards/idempotency-requirements.md: every mutating payment request carries an
// Idempotency-Key; keys are scoped per tenant and retained for 24 hours.

using System;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;

namespace Harbor.Payments
{
    public interface IIdempotencyStore
    {
        Task<IdempotencyRecord?> GetAsync(string tenantId, string key, CancellationToken ct);
        Task<bool> TryReserveAsync(IdempotencyRecord record, CancellationToken ct);
        Task CompleteAsync(string tenantId, string key, string responseJson, CancellationToken ct);
    }

    public sealed record IdempotencyRecord(
        string TenantId,
        string Key,
        string RequestHash,
        DateTimeOffset CreatedAt,
        DateTimeOffset ExpiresAt,
        string? ResponseJson);

    public sealed class IdempotencyConflictException : Exception
    {
        public IdempotencyConflictException(string key)
            : base($"Idempotency-Key '{key}' was reused with a different request body.") { }
    }

    public sealed class IdempotencyService
    {
        public static readonly TimeSpan RetentionWindow = TimeSpan.FromHours(24);
        private readonly IIdempotencyStore _store;

        public IdempotencyService(IIdempotencyStore store) => _store = store;

        /// <summary>
        /// Executes <paramref name="operation"/> at most once per (tenant, key). A replay with the same
        /// body returns the stored response; a replay with a different body raises a 409 conflict.
        /// </summary>
        public async Task<T> ExecuteOnceAsync<T>(string tenantId, string key, string requestBody,
            Func<CancellationToken, Task<T>> operation, Func<T, string> serialize, Func<string, T> deserialize,
            CancellationToken ct)
        {
            var hash = Hash(requestBody);
            var existing = await _store.GetAsync(tenantId, key, ct);
            if (existing is not null)
            {
                if (existing.RequestHash != hash) throw new IdempotencyConflictException(key);
                if (existing.ResponseJson is not null) return deserialize(existing.ResponseJson);
            }

            var now = DateTimeOffset.UtcNow;
            var reserved = await _store.TryReserveAsync(
                new IdempotencyRecord(tenantId, key, hash, now, now + RetentionWindow, null), ct);
            if (!reserved) throw new IdempotencyConflictException(key);

            var result = await operation(ct);
            await _store.CompleteAsync(tenantId, key, serialize(result), ct);
            return result;
        }

        /// <summary>Derive the key forwarded to providers that accept one, so Harbor and vendor dedupe agree.</summary>
        public static string DeriveProviderKey(string tenantId, string key) => Hash($"{tenantId}:{key}")[..32];

        private static string Hash(string value) =>
            Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(value))).ToLowerInvariant();
    }
}
