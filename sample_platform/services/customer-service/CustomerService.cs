// Harbor Platform — Customer Service
// System of record for customer profiles. CRM providers synchronise against this service;
// Harbor remains authoritative for identity fields (email, legal name).

using System;
using System.Collections.Generic;
using System.Threading;
using System.Threading.Tasks;

namespace Harbor.Customers
{
    public sealed record Customer(
        string Id, string TenantId, string Email, string GivenName, string FamilyName, string? Phone,
        string? CompanyName, IReadOnlyDictionary<string, string> ExternalReferences, long Version,
        DateTimeOffset UpdatedAt, bool Deleted);

    public sealed record CustomerChange(string CustomerId, long Version, string[] ChangedFields, DateTimeOffset ChangedAt);

    public interface ICustomerRepository
    {
        Task<Customer?> GetAsync(string tenantId, string customerId, CancellationToken ct);
        Task<Customer?> FindByEmailAsync(string tenantId, string normalizedEmail, CancellationToken ct);
        Task<IReadOnlyList<CustomerChange>> ChangesSinceAsync(string tenantId, long version, int limit, CancellationToken ct);
        Task<bool> SaveAsync(Customer customer, long expectedVersion, CancellationToken ct);
    }

    public sealed class CustomerService
    {
        private readonly ICustomerRepository _repo;
        public CustomerService(ICustomerRepository repo) => _repo = repo;

        public static string NormalizeEmail(string email) => email.Trim().ToLowerInvariant();

        public Task<Customer?> FindByEmailAsync(string tenantId, string email, CancellationToken ct) =>
            _repo.FindByEmailAsync(tenantId, NormalizeEmail(email), ct);

        /// <summary>Change feed used by outbound CRM sync (monotonic version per tenant).</summary>
        public Task<IReadOnlyList<CustomerChange>> GetChangesSinceAsync(string tenantId, long version, int limit, CancellationToken ct) =>
            _repo.ChangesSinceAsync(tenantId, version, Math.Clamp(limit, 1, 500), ct);

        /// <summary>Optimistic concurrency: returns false when another writer won.</summary>
        public Task<bool> UpdateAsync(Customer updated, long expectedVersion, CancellationToken ct) =>
            _repo.SaveAsync(updated with { Version = expectedVersion + 1, UpdatedAt = DateTimeOffset.UtcNow }, expectedVersion, ct);

        public async Task<Customer> LinkExternalReferenceAsync(string tenantId, string customerId, string vendorKey, string externalId, CancellationToken ct)
        {
            var c = await _repo.GetAsync(tenantId, customerId, ct) ?? throw new KeyNotFoundException(customerId);
            var refs = new Dictionary<string, string>(c.ExternalReferences) { [vendorKey] = externalId };
            var updated = c with { ExternalReferences = refs };
            await UpdateAsync(updated, c.Version, ct);
            return updated;
        }
    }
}
