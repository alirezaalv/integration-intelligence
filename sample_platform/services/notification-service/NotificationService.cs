// Harbor Platform — Notification Service
// Channel-agnostic customer notifications (email, SMS, in-app). Templates are keyed by event type
// and rendered per tenant locale. Used by payments (transfer.completed, transfer.failed) and CRM.

using System.Collections.Generic;
using System.Threading;
using System.Threading.Tasks;

namespace Harbor.Notifications
{
    public enum Channel { Email, Sms, InApp }

    public sealed record NotificationRequest(
        string TenantId, string CustomerId, string TemplateKey, IReadOnlyDictionary<string, string> Variables,
        IReadOnlyCollection<Channel> Channels, string DeduplicationKey);

    public interface ITemplateStore { Task<string?> GetAsync(string tenantId, string templateKey, string locale, CancellationToken ct); }
    public interface IChannelSender { Channel Channel { get; } Task SendAsync(string tenantId, string customerId, string body, CancellationToken ct); }
    public interface ISentLog { Task<bool> TryMarkSentAsync(string tenantId, string deduplicationKey, CancellationToken ct); }

    public sealed class NotificationService
    {
        private readonly ITemplateStore _templates;
        private readonly IEnumerable<IChannelSender> _senders;
        private readonly ISentLog _sentLog;

        public NotificationService(ITemplateStore templates, IEnumerable<IChannelSender> senders, ISentLog sentLog)
        {
            _templates = templates; _senders = senders; _sentLog = sentLog;
        }

        /// <summary>
        /// Sends at most once per DeduplicationKey, so replayed or duplicated domain events never notify twice.
        /// </summary>
        public async Task<bool> SendAsync(NotificationRequest request, string locale, CancellationToken ct)
        {
            if (!await _sentLog.TryMarkSentAsync(request.TenantId, request.DeduplicationKey, ct)) return false;
            var template = await _templates.GetAsync(request.TenantId, request.TemplateKey, locale, ct);
            if (template is null) return false;
            var body = Render(template, request.Variables);
            foreach (var sender in _senders)
                if (System.Linq.Enumerable.Contains(request.Channels, sender.Channel))
                    await sender.SendAsync(request.TenantId, request.CustomerId, body, ct);
            return true;
        }

        private static string Render(string template, IReadOnlyDictionary<string, string> vars)
        {
            foreach (var (k, v) in vars) template = template.Replace("{{" + k + "}}", v);
            return template;
        }
    }
}
