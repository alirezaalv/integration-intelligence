// Harbor Platform — Identity Service
// Scope and tenant-boundary enforcement shared by every Harbor API.

using System;
using System.Linq;
using System.Security.Claims;

namespace Harbor.Identity
{
    public sealed class ForbiddenException : Exception
    {
        public ForbiddenException(string message) : base(message) { }
    }

    public sealed class AuthorizationService
    {
        public const string TenantClaim = "harbor:tenant";
        public const string ScopeClaim = "scope";

        /// <summary>Resolves the caller's tenant from the token and requires the given scope.</summary>
        public TenantContext RequireScope(ClaimsPrincipal user, string scope)
        {
            var tenantId = user.FindFirst(TenantClaim)?.Value ?? throw new ForbiddenException("Token has no tenant claim.");
            var scopes = (user.FindFirst(ScopeClaim)?.Value ?? string.Empty).Split(' ', StringSplitOptions.RemoveEmptyEntries);
            if (!scopes.Contains(scope)) throw new ForbiddenException($"Missing scope {scope}.");
            return new TenantContext(tenantId, user.FindFirst(ClaimTypes.NameIdentifier)?.Value ?? "unknown", scopes);
        }

        /// <summary>Guards every repository read: a resource from another tenant is treated as not found.</summary>
        public static void EnsureSameTenant(TenantContext ctx, string resourceTenantId)
        {
            if (!string.Equals(ctx.TenantId, resourceTenantId, StringComparison.Ordinal))
                throw new ForbiddenException("Cross-tenant access denied.");
        }
    }
}
