# Architecture

## Layers
REST API, MCP server and Genie are thin wrappers over app/services.

## Order confirmation
preview_order creates a confirmation id (user, cart hash, expiry, single use).
place_order rejects anything else.

## Guardrails
Allergen, diet, budget and injection checks live in code.

## Ask vs act
TODO
