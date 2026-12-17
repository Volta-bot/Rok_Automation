# Proposal

## Why

Buying material chests from the VIP Shop is a manual step at the end of farming each character. The shop building looks different across civilizations and has no persistent icon to locate it.

## What Changes

- Add an opt-in post-farming action that runs after enabled city resource and forge work, before the next scheduled character or account switch.
- Share one slight City zoom-out between resource collection, forge work, and VIP Shop detection. Apply the same zoom-out when VIP buying is the only one of those actions enabled.
- Locate the shop building with civilization-specific image templates, open its popup, and use the detected VIP Shop button to enter the shop.
- Scroll to the blue-tier **Rương Mảnh Bản Vẽ Tự Chọn**, tap its **20.000** food button once, and use the adjacent quick-buy menu to buy the remaining stock. If the blue-tier offer is already marked **Đã bán hết**, close the shop and continue rotation.
- Make the purchase option initially unchecked for the selected emulator instance.
- Add a Test VIP Shop button to run the purchase on the currently open character while the instance is idle.

## Capabilities

### New Capabilities

### Modified Capabilities

- `city-tasks` gains the post-farming VIP material chest purchase routine.
- `desktop-control-center` gains the per-instance opt-in for the purchase routine.

## Impact

The change affects the farming controller, city automation, desktop options, and the worker setting used by each MuMu instance. Vietnamese game screenshots will supply the building, shop, and purchase-state templates and support recognition verification.
