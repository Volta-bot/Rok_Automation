# Proposal

## Why

Buying material chests from the VIP Shop is a manual step at the end of farming each character. The shop building looks different across civilizations and has no persistent icon to locate it.

## What Changes

- Add an opt-in post-farming action that runs after enabled city resource and forge work, before the next scheduled character or account switch.
- Locate the shop building with civilization-specific image templates, open its popup, and use the detected VIP Shop button to enter the shop.
- Search the shop with a bounded sequence of scrolls, purchase as many units of the identified material chest offer as stock and balance allow, and close the shop before returning to account rotation.
- Make the purchase option initially unchecked for the selected emulator instance.

## Capabilities

### New Capabilities

### Modified Capabilities

- `city-tasks` gains the post-farming VIP material chest purchase routine.
- `desktop-control-center` gains the per-instance opt-in for the purchase routine.

## Impact

The change affects the farming controller, city automation, desktop options, and the worker setting used by each MuMu instance. Vietnamese game screenshots will supply the building, shop, and purchase-state templates and support recognition verification.
