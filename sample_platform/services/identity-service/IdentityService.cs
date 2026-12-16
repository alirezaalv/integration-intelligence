// Harbor Platform — Identity Service
// Multi-tenant identity: resolves tenants, maps Harbor customers to external vendor identifiers,
// and stores per-tenant vendor credentials (client credentials, OAuth refresh tokens) in the
// credential vault. See authentication/auth-standards.md and multi-tenant-isolation.md.

using System;
using System.Collections.Generic;
using System.Threading;
using System.Threading.Tasks;

namespace Harbor.Identity
{
    public sealed record TenantContext(string TenantId, string UserId, IReadOnlyCollection<string> Scopes);

    /// <summary>One row per (tenant, Harbor customer, vendor). Vendors never see Harbor customer IDs directly.</summary>
    public sealed record ExternalIdentityMapping(
        string TenantId, string CustomerId, string VendorKey, string ExternalReference, DateTimeOffset CreatedAt);

    public sealed record VendorCredential(
        string TenantId, string VendorKey, string GrantType, string ClientId, string SecretRef,
        IReadOnlyCollection<string> Scopes, DateTimeOffset? AccessTokenExpiresAt);

    public interface IExternalIdentityStore
    {
        Task<ExternalIdentityMapping?> FindAsync(string tenantId, string customerId, string vendorKey, CancellationToken ct);
        Task<ExternalIdentityMapping?> FindByExternalAsync(string tenantId, string vendorKey, string externalReference, CancellationToken ct);
        Task SaveAsync(ExternalIdentityMapping mapping, CancellationToken ct);
    }

    public interface ICredentialVault
    {
        Task<VendorCredential?> GetAsync(string tenantId, string vendorKey, CancellationToken ct);
        Task<string> ResolveSecretAsync(string secretRef, CancellationToken ct);
    }

    public sealed class IdentityService
    {
        private readonly IExternalIdentityStore _mappings;
        private readonly ICredentialVault _vault;

        public IdentityService(IExternalIdentityStore mappings, ICredentialVault vault)
        {
            _mappings = mappings; _vault = vault;
        }

        /// <summary>
        /// Returns the opaque reference sent to a vendor for a Harbor customer, creating one on first use.
        /// References are random per (tenant, vendor) so vendors cannot correlate customers across tenants.
        /// </summary>
        public async Task<string> GetExternalReferenceAsync(string tenantId, string customerId, string vendorKey, CancellationToken ct)
        {
            var existing = await _mappings.FindAsync(tenantId, customerId, vendorKey, ct);
            if (existing is not null) return existing.ExternalReference;
            var reference = $"hb_{Guid.NewGuid():N}";
            await _mappings.SaveAsync(new ExternalIdentityMapping(tenantId, customerId, vendorKey, reference, DateTimeOffset.UtcNow), ct);
            return reference;
        }

        /// <summary>Reverse lookup used by webhook handlers to find the Harbor customer for a vendor event.</summary>
        public async Task<string?> ResolveCustomerAsync(string tenantId, string vendorKey, string externalReference, CancellationToken ct) =>
            (await _mappings.FindByExternalAsync(tenantId, vendorKey, externalReference, ct))?.CustomerId;

        /// <summary>Vendor credentials are always tenant-scoped. There is no platform-wide vendor credential.</summary>
        public async Task<VendorCredential> GetVendorCredentialAsync(string tenantId, string vendorKey, CancellationToken ct) =>
            await _vault.GetAsync(tenantId, vendorKey, ct)
            ?? throw new InvalidOperationException($"Tenant {tenantId} has no credential configured for vendor {vendorKey}.");
    }
}
