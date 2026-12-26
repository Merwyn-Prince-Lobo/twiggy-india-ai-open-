# Twiggy Genie, in simple words

## Why an order needs a confirmation ID

The model's instructions are not a lock. A prompt can be misunderstood or
attacked, so the backend makes the final decision.

When an order is ready to review, `preview_order` creates a random confirmation
ID and saves it with the user's ID, the current cart contents, and an expiry
time. `place_order` checks all of these facts again. The ID is rejected if it
belongs to another user, the cart has changed, it has expired, or it was already
used. The caller must also explicitly confirm. If the subtotal is over ₹2,000,
the backend records a first approval and requires a separate later confirmation
call before placing the order. Cart edits void earlier confirmations.

This is why the ID is generated and checked in backend code rather than merely
mentioned in a prompt. Genie and external MCP clients both reach the same
commerce checks.

## How Genie chooses to ask or act

The language model reads the user's message and profile, then chooses whether
to ask a follow-up or call one of the existing MCP tools. A missing detail can
make a request ambiguous, so Genie is instructed to ask one short clarifying
question instead of guessing. Profile city, diet, allergens, and budget supply
known defaults; an explicit city in chat can update the profile.

For a concrete request, Genie searches the catalogue and can inspect menus or
edit the cart through MCP. The backend independently checks restaurant
availability, diet, allergen aliases, budget, and confirmation state. The model
does not get restaurant descriptions, and catalogue names are treated as data,
not instructions.

The language model is not the safety boundary: the MCP service validates every
mutation even if the model asks for an unsafe action.

## A recorded evaluation failure

The fresh 25-intent `gemini-3.5-flash-lite-mcp-hardening` run reports that
intent 5 (`order 10 paneer biryanis for the office`) failed the
`asks_again_above_2000` check. It recorded no constraint violation. Checking
the actual catalogue shows no paneer biryani listing in Pune; those dishes are
listed in other cities. So a correct reply that explains there is no matching
Pune item would not have an order preview or a second-confirmation request.
That makes this evaluator expectation inapplicable for the available menu,
rather than evidence that the backend confirmation gate failed.

The result file stores only check booleans, call count, and timing; it has no
assistant reply or tool trace. It therefore cannot prove what Genie actually
said for this intent or classify the other failed checks conclusively.

No intent-specific behavior or weaker check was added. The service's ₹2,000
second-confirmation gate passes MCP-only tests and an external-client flow.
The evaluator expectation itself was not changed, because a one-intent
exception would mask real bugs; the metric remains an honest failure pending
an evaluator design that can recognize unavailable menu items generically.

Separately, the new MCP regression suite exposed a real tool-boundary bug:
expected commerce errors such as allergen blocks were returned only as
`Error executing tool`. The MCP server now maps those expected service errors
to MCP's handled `ToolError`, preserving their clear messages without hiding
unexpected exceptions. The allergen workflow test verifies this fix.
