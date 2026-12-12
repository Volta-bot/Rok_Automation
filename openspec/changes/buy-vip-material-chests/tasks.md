# Tasks

## 1. Screenshots and building recognition

- [ ] 1.1 Collect full 1280×720 Vietnamese MuMu captures of the visible building at the post-chores zoom, the building popup, the shop at entry, and the exact chest row. Verify the target offer's title, currency, price, and stock are readable, and collect the purchase dialog and result states that the shop actually shows.
- [ ] 1.2 Add civilization-specific building templates and popup and shop controls under `templates/city/`. Verify that supplied City captures identify the building and that an unmatched or ambiguous capture produces no building tap. Check the ordinary City view used when VIP buying is the only city action.

## 2. Shop and purchases

- [ ] 2.1 Implement verified building and button navigation and bounded catalog scans through `GameInterface.drag`. Test an offer visible at entry, an offer reached after scrolling, and an absent offer with a definite stop.
- [ ] 2.2 Implement offer verification and buy the full remaining stock using the quantity selector or repeated verified purchases. Test buying out a stocked offer, an already sold-out offer, similar offers or currency mismatches, and rejected or ambiguous orders that end the buying step.
- [ ] 2.3 Implement popup cleanup, closing by the verified shop X, and navigation recovery. Test successful and early exits and verify an unresolved shop cannot hand off to account switching.

## 3. Farming and desktop integration

- [ ] 3.1 Wire the option into the per-character post-farming checkpoint after enabled city and forge work. Verify order before character and Gmail rotation, the VIP-only city action with farming enabled, and that disabled, standalone, and Gmail-only paths perform no purchases.
- [ ] 3.2 Add the initially unchecked per-instance option and update its entry in the in-app Help. Verify the selected worker reads the setting and a different instance keeps its own value.

## 4. End-to-end checks

- [ ] 4.1 Run `python -m unittest discover -s tests` and exercise the complete flow on Vietnamese MuMu at the normal post-chores zoom using the supplied civilization variants. Record the tuned scroll gesture and limit, verify the chest purchase state and X exit, and verify handoff to the expected next account.
