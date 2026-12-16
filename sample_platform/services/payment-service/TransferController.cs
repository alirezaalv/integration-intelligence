// Harbor Platform — Payment Service public API (see contracts/payment-service.yaml)

using System.Threading;
using System.Threading.Tasks;
using Harbor.Identity;
using Microsoft.AspNetCore.Mvc;

namespace Harbor.Payments.Api
{
    [ApiController]
    [Route("v1/transfers")]
    public sealed class TransferController : ControllerBase
    {
        private readonly TransferService _transfers;
        private readonly AuthorizationService _authz;

        public TransferController(TransferService transfers, AuthorizationService authz)
        {
            _transfers = transfers; _authz = authz;
        }

        [HttpPost]
        public async Task<IActionResult> Create([FromBody] InitiateTransferCommand cmd,
            [FromHeader(Name = "Idempotency-Key")] string? idempotencyKey, CancellationToken ct)
        {
            var tenant = _authz.RequireScope(User, "payments:write");
            if (string.IsNullOrWhiteSpace(idempotencyKey))
                return Problem(statusCode: 400, title: "Idempotency-Key header is required", type: "https://errors.harbor.example/idempotency-key-missing");
            try
            {
                var transfer = await _transfers.InitiateTransferAsync(tenant, cmd, idempotencyKey, ct);
                return Accepted($"/v1/transfers/{transfer.Id}", transfer);
            }
            catch (IdempotencyConflictException ex)
            {
                return Problem(statusCode: 409, title: ex.Message, type: "https://errors.harbor.example/idempotency-conflict");
            }
        }

        [HttpGet("{transferId}")]
        public async Task<IActionResult> Get(string transferId, CancellationToken ct)
        {
            var tenant = _authz.RequireScope(User, "payments:read");
            return Ok(await _transfers.GetTransferAsync(tenant, transferId, ct));
        }

        [HttpPost("{transferId}/cancel")]
        public async Task<IActionResult> Cancel(string transferId, CancellationToken ct)
        {
            var tenant = _authz.RequireScope(User, "payments:write");
            return await _transfers.CancelTransferAsync(tenant, transferId, ct) switch
            {
                CancelOutcome.Cancelled => Ok(),
                CancelOutcome.NotCancellable => Problem(statusCode: 409, title: "Transfer can no longer be cancelled"),
                CancelOutcome.ProviderUnsupported => Problem(statusCode: 422, title: "Provider does not support cancellation"),
                _ => Problem(statusCode: 502, title: "Provider rejected cancellation"),
            };
        }
    }
}
