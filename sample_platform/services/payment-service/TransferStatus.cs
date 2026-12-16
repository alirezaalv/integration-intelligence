// Harbor Platform — Payment Service
// Canonical transfer state machine. Provider adapters map vendor states onto these values.

using System;
using System.Collections.Generic;

namespace Harbor.Payments
{
    public enum TransferStatus
    {
        Pending,      // accepted by Harbor, not yet acknowledged by provider
        Processing,   // acknowledged by provider, funds in flight
        Completed,    // settled at destination institution
        Failed,       // rejected by provider or institution
        Cancelled,    // cancelled before settlement
        Returned,     // settled then reversed by the receiving institution
    }

    public static class TransferStateMachine
    {
        private static readonly Dictionary<TransferStatus, TransferStatus[]> Allowed = new()
        {
            [TransferStatus.Pending] = new[] { TransferStatus.Processing, TransferStatus.Failed, TransferStatus.Cancelled },
            [TransferStatus.Processing] = new[] { TransferStatus.Completed, TransferStatus.Failed, TransferStatus.Cancelled },
            [TransferStatus.Completed] = new[] { TransferStatus.Returned },
            [TransferStatus.Failed] = Array.Empty<TransferStatus>(),
            [TransferStatus.Cancelled] = Array.Empty<TransferStatus>(),
            [TransferStatus.Returned] = Array.Empty<TransferStatus>(),
        };

        /// <summary>
        /// Webhooks can arrive out of order (see webhook-processing-standards). A transition that is
        /// not allowed is ignored and logged rather than applied.
        /// </summary>
        public static bool CanTransition(TransferStatus from, TransferStatus to) =>
            from == to || Array.IndexOf(Allowed[from], to) >= 0;

        public static bool IsTerminal(TransferStatus status) => Allowed[status].Length == 0;

        public static bool IsCancellable(TransferStatus status) =>
            status is TransferStatus.Pending or TransferStatus.Processing;
    }
}
