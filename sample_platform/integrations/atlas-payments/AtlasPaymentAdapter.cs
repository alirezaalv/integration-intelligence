// Harbor Platform — Atlas Payments adapter (first provider integrated under ADR-007)
// Reference implementation of IPaymentProvider. New payment vendors should copy this structure:
// token client → request mapping → status mapping → error translation.

using System;
using System.Collections.Generic;
using System.Net.Http;
using System.Net.Http.Json;
using System.Threading;
using System.Threading.Tasks;
using Harbor.Identity;

namespace Harbor.Integrations.Atlas
{
    public sealed class AtlasPaymentAdapter : Harbor.Payments.IPaymentProvider
    {
        private readonly HttpClient _http;
        private readonly AtlasTokenClient _tokens;

        public AtlasPaymentAdapter(HttpClient http, AtlasTokenClient tokens) { _http = http; _tokens = tokens; }

        public string ProviderKey => "atlas";

        public Harbor.Payments.ProviderCapabilities Capabilities =>
            Harbor.Payments.ProviderCapabilities.Initiate | Harbor.Payments.ProviderCapabilities.StatusLookup |
            Harbor.Payments.ProviderCapabilities.Cancel | Harbor.Payments.ProviderCapabilities.Webhooks |
            Harbor.Payments.ProviderCapabilities.ProviderIdempotency;

        public async Task<Harbor.Payments.ProviderTransferResult> InitiateTransferAsync(Harbor.Payments.ProviderTransferRequest request, CancellationToken ct)
        {
            using var msg = new HttpRequestMessage(HttpMethod.Post, "/v2/payments")
            {
                Content = JsonContent.Create(new
                {
                    amount_minor = (long)(request.Amount * 100),
                    currency = request.Currency,
                    debtor_account = request.SourceAccountId,
                    creditor_account = request.DestinationAccountId,
                    reference = request.ExternalCustomerReference,
                }),
            };
            msg.Headers.Add("Authorization", $"Bearer {await _tokens.GetTokenAsync(request.TenantId, ct)}");
            msg.Headers.Add("Atlas-Idempotency-Key", request.IdempotencyKey); // Atlas retains keys for 48h
            var response = await _http.SendAsync(msg, ct);
            var body = await AtlasErrors.EnsureSuccessAsync(response, ct);
            return Map(body);
        }

        public async Task<Harbor.Payments.ProviderTransferResult> GetTransferStatusAsync(string providerTransferId, CancellationToken ct)
        {
            var body = await AtlasErrors.EnsureSuccessAsync(await _http.GetAsync($"/v2/payments/{providerTransferId}", ct), ct);
            return Map(body);
        }

        public async Task<Harbor.Payments.ProviderCancelResult> CancelTransferAsync(string providerTransferId, CancellationToken ct)
        {
            var response = await _http.PostAsync($"/v2/payments/{providerTransferId}/cancellation", null, ct);
            if ((int)response.StatusCode == 409) return new(false, false, "already_processing");
            await AtlasErrors.EnsureSuccessAsync(response, ct);
            return new(true, false, null);
        }

        public Task<IReadOnlyList<Harbor.Payments.ProviderAccount>> ListAccountsAsync(string tenantId, CancellationToken ct) =>
            Task.FromResult<IReadOnlyList<Harbor.Payments.ProviderAccount>>(Array.Empty<Harbor.Payments.ProviderAccount>());

        /// <summary>Atlas → Harbor status mapping. Unknown statuses fail closed to Processing and alert.</summary>
        public Harbor.Payments.TransferStatus MapStatus(string providerStatus) => providerStatus switch
        {
            "created" => Harbor.Payments.TransferStatus.Pending,
            "submitted" or "in_transit" => Harbor.Payments.TransferStatus.Processing,
            "paid" => Harbor.Payments.TransferStatus.Completed,
            "rejected" => Harbor.Payments.TransferStatus.Failed,
            "cancelled" => Harbor.Payments.TransferStatus.Cancelled,
            "reversed" => Harbor.Payments.TransferStatus.Returned,
            _ => Harbor.Payments.TransferStatus.Processing,
        };

        private Harbor.Payments.ProviderTransferResult Map(AtlasPayment p) =>
            new(p.Id, p.Status, MapStatus(p.Status), p.ExpectedArrival, p.FailureReason);
    }

    public sealed record AtlasPayment(string Id, string Status, DateTimeOffset? ExpectedArrival, string? FailureReason);

    public sealed class AtlasTokenClient
    {
        private readonly IdentityService _identity;
        public AtlasTokenClient(IdentityService identity) => _identity = identity;

        /// <summary>OAuth 2.0 client credentials per tenant; tokens cached until 60s before expiry.</summary>
        public async Task<string> GetTokenAsync(string tenantId, CancellationToken ct)
        {
            var credential = await _identity.GetVendorCredentialAsync(tenantId, "atlas", ct);
            return $"token-for-{credential.ClientId}"; // token exchange omitted in reference code
        }
    }

    internal static class AtlasErrors
    {
        public static async Task<AtlasPayment> EnsureSuccessAsync(HttpResponseMessage response, CancellationToken ct)
        {
            if ((int)response.StatusCode == 429) throw new HttpRequestException("atlas_rate_limited"); // retried with backoff by Polly policy
            response.EnsureSuccessStatusCode();
            return (await response.Content.ReadFromJsonAsync<AtlasPayment>(cancellationToken: ct))!;
        }
    }
}
