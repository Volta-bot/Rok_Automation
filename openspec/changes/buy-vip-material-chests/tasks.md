# Tasks

## 1. Screenshots and building recognition

- [ ] 1.1 Use the supplied Germany building and popup-button crops, the shop entry, and the stocked, quick-buy, and sold-out chest captures as references. Verify matching and click placement on full 1280×720 Vietnamese MuMu frames of the City view, building popup, and shop showing the target card.
- [ ] 1.2 Add civilization-specific building templates and popup and shop controls under `templates/city/`. Verify that supplied City captures at the shared slight zoom-out identify the building and that an unmatched or ambiguous capture produces no building tap.

## 2. Shop and purchases

- [ ] 2.1 Implement verified building and button navigation and bounded catalog scans through `GameInterface.drag`. Test an offer visible at entry, an offer reached after scrolling, and an absent offer with a definite stop.
- [ ] 2.2 Verify the exact title and **20.000** food button on the same card. Test the single price tap, stock changing from 15 to 14, selection of **x14** beside **x5**, dynamic quantities, **Đã bán hết** before and after buying, rejection of lookalike offers, and an unreadable or mismatched quick-buy quantity.
- [ ] 2.3 Implement popup cleanup, closing by the verified shop X, and navigation recovery. Test successful and early exits and verify an unresolved shop cannot hand off to account switching.

## 3. Farming and desktop integration

- [ ] 3.1 Wire the option into the per-character post-farming checkpoint after enabled city and forge work. Verify order before character and Gmail rotation, the VIP-only city action with farming enabled, and that disabled, standalone, and Gmail-only paths perform no purchases.
- [ ] 3.2 Add the initially unchecked per-instance option and update its entry in the in-app Help. Verify the selected worker reads the setting and a different instance keeps its own value.
- [ ] 3.3 Share the existing slight City zoom-out across resource collection, forge work, and VIP buying at each checkpoint. Verify exactly one zoom before building detection with VIP buying alone, with resource collection, with forge, and with both city chores enabled.

## 4. End-to-end checks

- [ ] 4.1 Run `python -m unittest discover -s tests` and exercise the complete flow on Vietnamese MuMu at the normal post-chores zoom using the supplied civilization variants. Record the tuned scroll gesture and limit, verify the chest purchase state and X exit, and verify handoff to the expected next account.
