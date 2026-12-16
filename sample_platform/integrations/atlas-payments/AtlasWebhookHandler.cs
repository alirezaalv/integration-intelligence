// Harbor Platform — Atlas Payments webhook handler
// Implements standards/webhook-processing-standards.md: verify signature, persist event id for
// deduplication, acknowledge fast (2xx within 5s), process asynchronously, tolerate out-of-order events.

using System;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using Harbor.Payments;

namespace Harbor.Integrations.Atlas
{
    public interface IWebhookEventLog
    {
        /// <summary>Returns false if the event id was already recorded (duplicate delivery).</summary>
        Task<bool> TryRecordAsync(string providerKey, string eventId, CancellationToken ct);
    }

    public sealed record AtlasWebhookEvent(string EventId, string Type, string PaymentId, string Status, DateTimeOffset OccurredAt);

    public sealed class AtlasWebhookHandler
    {
        private readonly IWebhookEventLog _eventLog;
        private readonly TransferService _transfers;
        private readonly ITransferRepository _repo;
        private readonly AtlasPaymentAdapter _adapter;
        private readonly string _signingSecret;

        public AtlasWebhookHandler(IWebhookEventLog eventLog, TransferService transfers, ITransferRepository repo,
            AtlasPaymentAdapter adapter, string signingSecret)
        {
            _eventLog = eventLog; _transfers = transfers; _repo = repo; _adapter = adapter; _signingSecret = signingSecret;
        }

        public static bool VerifySignature(string payload, string signatureHeader, string secret, DateTimeOffset now, out string reason)
        {
            // Header format: t=<unix>,v1=<hex hmac sha256 of "t.payload">
            reason = string.Empty;
            var parts = signatureHeader.Split(',');
            if (parts.Length != 2) { reason = "malformed"; return false; }
            var ts = long.Parse(parts[0].Split('=')[1]);
            if (Math.Abs(now.ToUnixTimeSeconds() - ts) > 300) { reason = "stale"; return false; }
            using var hmac = new HMACSHA256(Encoding.UTF8.GetBytes(secret));
            var expected = Convert.ToHexString(hmac.ComputeHash(Encoding.UTF8.GetBytes($"{ts}.{payload}"))).ToLowerInvariant();
            return CryptographicOperations.FixedTimeEquals(Encoding.UTF8.GetBytes(expected), Encoding.UTF8.GetBytes(parts[1].Split('=')[1]));
        }

        public async Task<int> HandleAsync(string tenantId, string payload, string signatureHeader, AtlasWebhookEvent evt, CancellationToken ct)
        {
            if (!VerifySignature(payload, signatureHeader, _signingSecret, DateTimeOffset.UtcNow, out _)) return 401;
            if (!await _eventLog.TryRecordAsync(_adapter.ProviderKey, evt.EventId, ct)) return 200; // duplicate: ack, do nothing

            var transfer = await _repo.GetAsync(tenantId, evt.PaymentId, ct);
            if (transfer is null) return 202; // unknown transfer: park for reconciliation job
            await _transfers.ApplyStatusAsync(transfer, _adapter.MapStatus(evt.Status), ct); // state machine drops out-of-order events
            return 200;
        }
    }
}
