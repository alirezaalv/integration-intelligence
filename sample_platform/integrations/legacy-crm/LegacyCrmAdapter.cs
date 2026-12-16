// Harbor Platform — Legacy CRM adapter (Beacon CRM, scheduled for replacement)
// Implements ICrmProvider using Beacon's REST API with a per-tenant API key.
// Known limitations recorded in previous-integrations/legacy-crm-integration-prd.md:
//  - offset pagination (page/per_page) causes skipped records under concurrent writes
//  - no change feed: inbound sync polls updated_since with a 5 minute overlap window
//  - deletions are soft deletes (archived=true)

using System;
using System.Collections.Generic;
using System.Linq;
using System.Net.Http;
using System.Net.Http.Json;
using System.Threading;
using System.Threading.Tasks;
using Harbor.Crm;
using Harbor.Identity;

namespace Harbor.Integrations.LegacyCrm
{
    public sealed class LegacyCrmAdapter : ICrmProvider
    {
        private readonly HttpClient _http;
        private readonly IdentityService _identity;
        private static readonly TimeSpan OverlapWindow = TimeSpan.FromMinutes(5);

        public LegacyCrmAdapter(HttpClient http, IdentityService identity) { _http = http; _identity = identity; }

        public string ProviderKey => "beacon";

        public async Task<CrmContact?> FindContactByEmailAsync(string tenantId, string email, CancellationToken ct)
        {
            await AuthorizeAsync(tenantId, ct);
            var page = await _http.GetFromJsonAsync<BeaconPage>($"/api/people?email={Uri.EscapeDataString(email)}", ct);
            return page?.Items.Select(Map).FirstOrDefault();
        }

        public async Task<CrmContact> UpsertContactAsync(string tenantId, CrmContact contact, CancellationToken ct)
        {
            await AuthorizeAsync(tenantId, ct);
            var response = contact.ExternalId is null
                ? await _http.PostAsJsonAsync("/api/people", contact, ct)
                : await _http.PutAsJsonAsync($"/api/people/{contact.ExternalId}", contact, ct);
            response.EnsureSuccessStatusCode();
            return Map((await response.Content.ReadFromJsonAsync<BeaconPerson>(cancellationToken: ct))!);
        }

        public async Task<CrmChangePage> GetChangesAsync(string tenantId, string? cursor, CancellationToken ct)
        {
            await AuthorizeAsync(tenantId, ct);
            var since = cursor is null ? DateTimeOffset.UtcNow.AddDays(-1) : DateTimeOffset.Parse(cursor) - OverlapWindow;
            var page = await _http.GetFromJsonAsync<BeaconPage>($"/api/people?updated_since={since:O}&per_page=100", ct);
            var contacts = page!.Items.Select(Map).ToList();
            var next = contacts.Count == 0 ? cursor : contacts.Max(c => c.UpdatedAt)!.Value.ToString("O");
            return new CrmChangePage(contacts, next, page.Items.Count == 100);
        }

        public async Task DeleteContactAsync(string tenantId, string externalId, CancellationToken ct)
        {
            await AuthorizeAsync(tenantId, ct);
            (await _http.PatchAsJsonAsync($"/api/people/{externalId}", new { archived = true }, ct)).EnsureSuccessStatusCode();
        }

        private async Task AuthorizeAsync(string tenantId, CancellationToken ct)
        {
            var credential = await _identity.GetVendorCredentialAsync(tenantId, ProviderKey, ct);
            _http.DefaultRequestHeaders.Remove("X-Api-Key");
            _http.DefaultRequestHeaders.Add("X-Api-Key", credential.SecretRef);
        }

        private static CrmContact Map(BeaconPerson p) =>
            new(p.Id, p.Email, p.FirstName, p.LastName, p.Phone, p.Organization, p.OwnerName, p.Stage, p.UpdatedAt);
    }

    public sealed record BeaconPerson(string Id, string Email, string FirstName, string LastName, string? Phone,
        string? Organization, string? OwnerName, string? Stage, DateTimeOffset UpdatedAt);

    public sealed record BeaconPage(List<BeaconPerson> Items, int Page, int PerPage);
}
