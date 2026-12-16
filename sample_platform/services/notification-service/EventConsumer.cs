// Harbor Platform — Notification Service
// Consumes domain events from the event bus and turns them into customer notifications.
// Subscribed topics: payments.transfer.status-changed, crm.contact.updated

using System.Collections.Generic;
using System.Threading;
using System.Threading.Tasks;

namespace Harbor.Notifications
{
    public sealed record TransferStatusChangedEvent(string TenantId, string TransferId, string CustomerId, string From, string To);
    public sealed record ContactUpdatedEvent(string TenantId, string CustomerId, string Source, string[] ChangedFields);

    public sealed class EventConsumer
    {
        public static readonly string[] Topics = { "payments.transfer.status-changed", "crm.contact.updated" };
        private readonly NotificationService _notifications;

        public EventConsumer(NotificationService notifications) => _notifications = notifications;

        public Task HandleTransferStatusChangedAsync(TransferStatusChangedEvent evt, CancellationToken ct)
        {
            var template = evt.To switch
            {
                "Completed" => "transfer.completed",
                "Failed" => "transfer.failed",
                "Cancelled" => "transfer.cancelled",
                "Returned" => "transfer.returned",
                _ => null,
            };
            if (template is null) return Task.CompletedTask; // intermediate states are not customer-facing

            return _notifications.SendAsync(new NotificationRequest(evt.TenantId, evt.CustomerId, template,
                new Dictionary<string, string> { ["transferId"] = evt.TransferId },
                new[] { Channel.Email, Channel.InApp }, DeduplicationKey: $"{evt.TransferId}:{evt.To}"), "en", ct);
        }

        public Task HandleContactUpdatedAsync(ContactUpdatedEvent evt, CancellationToken ct) =>
            _notifications.SendAsync(new NotificationRequest(evt.TenantId, evt.CustomerId, "profile.updated",
                new Dictionary<string, string> { ["source"] = evt.Source }, new[] { Channel.InApp },
                DeduplicationKey: $"{evt.CustomerId}:{string.Join(',', evt.ChangedFields)}:{evt.Source}"), "en", ct);
    }
}
