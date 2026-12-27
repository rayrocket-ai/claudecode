# ray-listing-inbox

Ray Homes version of the "Claude sells it on Marketplace" idea.

- `ray-listing-post`: drop listing photos, get a buyer post (no price, no address, keyword call to action) and an agent post, plus nearby sold comps with source links when you ask for a price check.
- `ray-listing-inbox`: Claude in Chrome goes through Messenger, Marketplace and Instagram DMs, finds everyone who messaged ALPHA, BUTTONLEAF or about a listing, drafts each reply (price, address, tour link, lender and sell-first questions, two showing times) and sends only the ones you approve. Offers and price talk always come back to you.

## Setup (once, on your Mac)
1. Claude desktop app: Settings, Connectors, add Claude in Chrome. Sign in to Facebook and Instagram in that Chrome.
2. Install this plugin (save it to your claude.ai account, it then shows under Plugins).
3. Fill in the tour links (and the 53-alpha MLS number) in `listings.md`.

## Use
- "Make a post for 53-alpha" and attach photos.
- "Work my listing inbox for the last 3 days."
