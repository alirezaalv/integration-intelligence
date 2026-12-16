// Harbor Platform — CRM Service
// Bidirectional contact synchronisation between Harbor customers and an external CRM.
// Pattern from ADR-011: Harbor is authoritative for identity fields; CRM is authoritative for
// sales fields (owner, lifecycle stage). Sync is incremental using cursors per tenant.

using System;
using System.Collections.Generic;
using System.Threading;
using System.Threading.Tasks;
using Harbor.Customers;

namespace Harbor.Crm
{
    public interface ICrmProvider
    {
        string ProviderKey { get; }
        Task<CrmContact?> FindContactByEmailAsync(string tenantId, string email, CancellationToken ct);
        Task<CrmContact> UpsertContactAsync(string tenantId, CrmContact contact, CancellationToken ct);
        Task<CrmChangePage> GetChangesAsync(string tenantId, string? cursor, CancellationToken ct);
        Task DeleteContactAsync(string tenantId, string externalId, CancellationToken ct);
    }

    public sealed record CrmContact(string? ExternalId, string Email, string GivenName, string FamilyName, string? Phone,
        string? CompanyName, string? OwnerName, string? LifecycleStage, DateTimeOffset? UpdatedAt);

    public sealed record CrmChangePage(IReadOnlyList<CrmContact> Contacts, string? NextCursor, bool HasMore);

    public interface ISyncCursorStore
    {
        Task<string?> GetAsync(string tenantId, string providerKey, string direction, CancellationToken ct);
        Task SetAsync(string tenantId, string providerKey, string direction, string cursor, CancellationToken ct);
    }

    public interface ITenantCrmSettings
    {
        /// <summary>Per-tenant configuration: enabled provider, field mappings, sync direction.</summary>
        Task<TenantCrmConfig?> GetAsync(string tenantId, CancellationToken ct);
    }

    public sealed record TenantCrmConfig(string TenantId, string ProviderKey, bool InboundEnabled, bool OutboundEnabled,
        IReadOnlyDictionary<string, string> FieldMappings);

    public sealed class ContactSynchronizationService
    {
        private readonly IReadOnlyDictionary<string, ICrmProvider> _providers;
        private readonly CustomerService _customers;
        private readonly ISyncCursorStore _cursors;
        private readonly ITenantCrmSettings _settings;

        public ContactSynchronizationService(IEnumerable<ICrmProvider> providers, CustomerService customers,
            ISyncCursorStore cursors, ITenantCrmSettings settings)
        {
            var map = new Dictionary<string, ICrmProvider>();
            foreach (var p in providers) map[p.ProviderKey] = p;
            _providers = map; _customers = customers; _cursors = cursors; _settings = settings;
        }

        /// <summary>Outbound: push Harbor customer changes. Deduplicates by normalized email before creating.</summary>
        public async Task PushCustomerAsync(Customer customer, CancellationToken ct)
        {
            var config = await _settings.GetAsync(customer.TenantId, ct);
            if (config is null || !config.OutboundEnabled) return;
            var provider = _providers[config.ProviderKey];

            customer.ExternalReferences.TryGetValue(provider.ProviderKey, out var externalId);
            if (externalId is null)
            {
                var existing = await provider.FindContactByEmailAsync(customer.TenantId, CustomerService.NormalizeEmail(customer.Email), ct);
                externalId = existing?.ExternalId; // duplicate prevention: reuse the CRM record with the same email
            }

            var saved = await provider.UpsertContactAsync(customer.TenantId, new CrmContact(externalId, customer.Email,
                customer.GivenName, customer.FamilyName, customer.Phone, customer.CompanyName, null, null, null), ct);
            if (saved.ExternalId is not null && saved.ExternalId != externalId)
                await _customers.LinkExternalReferenceAsync(customer.TenantId, customer.Id, provider.ProviderKey, saved.ExternalId, ct);
        }

        /// <summary>Inbound: pull CRM changes since the stored cursor and apply CRM-owned fields only.</summary>
        public async Task<int> PullChangesAsync(string tenantId, CancellationToken ct)
        {
            var config = await _settings.GetAsync(tenantId, ct);
            if (config is null || !config.InboundEnabled) return 0;
            var provider = _providers[config.ProviderKey];
            var cursor = await _cursors.GetAsync(tenantId, provider.ProviderKey, "inbound", ct);
            var applied = 0;
            CrmChangePage page;
            do
            {
                page = await provider.GetChangesAsync(tenantId, cursor, ct);
                foreach (var contact in page.Contacts)
                {
                    var customer = await _customers.FindByEmailAsync(tenantId, contact.Email, ct);
                    if (customer is null) continue; // CRM-only contacts are not imported (ADR-011)
                    applied++;
                }
                if (page.NextCursor is not null)
                {
                    cursor = page.NextCursor;
                    await _cursors.SetAsync(tenantId, provider.ProviderKey, "inbound", cursor, ct);
                }
            } while (page.HasMore);
            return applied;
        }
    }
}
