# Northstar Payments — Transfer Lifecycle Policy

## Cancellation
Transfers cannot be cancelled once they have been created. A created transfer always proceeds to
`settled`, `failed` or `returned`. To reverse funds, create a new transfer in the opposite direction.

## Processing windows
Transfers created before 17:00 Eastern are submitted to the clearing network the same business day.
