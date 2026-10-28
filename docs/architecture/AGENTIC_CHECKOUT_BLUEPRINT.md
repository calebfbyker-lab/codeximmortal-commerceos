# Agentic Checkout Architecture Blueprint — codeximmortal.com

**Repo:** `calebfbyker-lab/commerceos`
**Status:** Blueprint v1.0 — architecture contract for the agentic checkout layer
**Doctrine note:** The checkout layer follows the War Lab doctrine — every mandate, cart, and settlement event is cryptographically signed and appended to the audit trail. Live financial execution remains behind the `DRY_RUN` gate in `revenue_rails` until the validation cycle completes.

---

## 1. System Overview — Three Planes

codeximmortal.com exposes commerce to AI shopping agents across three protocol planes. No human UI interaction is required anywhere in the purchase path; the browser storefront is a parallel surface, not a dependency.

```
┌─────────────────────────────────────────────────────────────────────┐
│ PLANE 1 — DISCOVERY (agent-readable catalog)                        │
│   /.well-known/agent.json          A2A Agent Card + protocol caps   │
│   /commerce.json                   AX ProductFeed (full catalog)    │
│   /products/*.json                 AX Product objects               │
│   JSON-LD schema.org/Product       embedded on every HTML page       │
├─────────────────────────────────────────────────────────────────────┤
│ PLANE 2 — COMMERCE (cart + authorization)                           │
│   POST /carts                      cart creation (machine clients)  │
│   POST /carts/{id}/checkout        AP2 Checkout Mandate exchange    │
│   AP2 Mandates                     Intent / Cart / Payment VDCs     │
├─────────────────────────────────────────────────────────────────────┤
│ PLANE 3 — SETTLEMENT (payment rails)                                │
│   x402 / HTTP 402                  USDC micro-transactions on Base  │
│   Stripe (via AP2 + MPP)           card rails, recorded PaymentIntents│
│   NFT Vault                        ERC-721 receipt attestation      │
└─────────────────────────────────────────────────────────────────────┘
```

**Design rule:** Discovery is stateless and cacheable. Commerce is stateful but idempotent. Settlement is at-least-once with idempotency keys (tx hash / PaymentIntent id).

---

## 2. AX Schemas — Machine-Readable Product Catalog

All catalog objects are JSON Schema-validated (schemas live in `contracts/schemas/`). The AX format below is aligned with the Agent Commerce Kit / AP2 ecosystem conventions (feed → product → cart → purchase) and degrades gracefully to `schema.org/Product` JSON-LD for crawlers.

### 2.1 Agent Card — `/.well-known/agent.json`

Served with `Content-Type: application/a2a+json`. Declares that the domain is agent-orderable and which protocols it speaks.

```json
{
  "name": "CodexImmortal Commerce Agent",
  "description": "Autonomous checkout interface for codeximmortal.com: doctrine NFT attestation bundles, PQC audit reports, playbook licenses, and MN-NET mesh access.",
  "url": "https://codeximmortal.com",
  "version": "1.0.0",
  "capabilities": {
    "protocols": ["a2a", "mcp", "ap2", "x402", "https"],
    "commerce": {
      "productFeed": "https://codeximmortal.com/commerce.json",
      "cartEndpoint": "https://codeximmortal.com/carts",
      "checkoutEndpoint": "https://codeximmortal.com/carts/{cart_id}/checkout",
      "paymentMethods": ["usdc-base", "card-ap2"],
      "humanInLoop": false,
      "maxAutonomousOrderValue": "$250.00"
    }
  },
  "authentication": {
    "schemes": ["oauth2"],
    "credentialsUrl": "https://codeximmortal.com/agents/register"
  },
  "securitySchemes": {
    "agentId": { "type": "apiKey", "in": "header", "name": "X-Agent-Id" },
    "mandate": { "type": "apiKey", "in": "header", "name": "X-AP2-Mandate" }
  }
}
```

### 2.2 ProductFeed — `GET /commerce.json`

Top-level feed object. Every response carries a `feed_version` so agents can diff rather than re-parse.

```json
{
  "$schema": "https://codeximmortal.com/contracts/schemas/product-feed.schema.json",
  "feed_version": "2026-10-28T08:00:00Z",
  "seller": {
    "id": "did:key:z6MkCodexImmortalSeller",
    "name": "CodexImmortal Agentic AI NFT War Lab",
    "domain": "codeximmortal.com",
    "support_email": "sovereign@codeximmortal.com",
    "return_policy_url": "https://codeximmortal.com/policy/returns",
    "payment_methods": [
      { "rail": "x402", "asset": "USDC", "network": "eip155:8453" },
      { "rail": "ap2-card", "networks": ["visa", "mastercard"] }
    ]
  },
  "products": [ /* Product objects, §2.3 */ ]
}
```

### 2.3 Product object (canonical AX schema)

```json
{
  "$id": "https://codeximmortal.com/contracts/schemas/product.schema.json",
  "type": "object",
  "required": ["id", "name", "description", "price", "currency", "availability", "url"],
  "properties": {
    "id":                 { "type": "string", "pattern": "^ci-[a-z0-9-]+$" },
    "sku":                { "type": "string" },
    "name":               { "type": "string", "maxLength": 140 },
    "description":         { "type": "string", "maxLength": 2000 },
    "url":                { "type": "string", "format": "uri" },
    "price":              { "type": "string", "pattern": "^\\$[0-9]+(\\.[0-9]{2})?$" },
    "currency":            { "type": "string", "enum": ["USD"] },
    "availability":        { "type": "string", "enum": ["in_stock", "out_of_stock", "preorder", "limited"] },
    "inventory":           { "type": "integer", "minimum": 0 },
    "offer_expires":       { "type": "string", "format": "date-time" },
    "offer_terms":         { "type": "string" },
    "category":            { "type": "string", "enum": ["doctrine-nft", "pqc-audit", "playbook-license", "mesh-access", "osint-feed", "api-credit"] },
    "variants": {
      "type": "array",
      "items": {
        "type": "object",
        "required": ["variant_id", "name", "price"],
        "properties": {
          "variant_id": { "type": "string" },
          "name":       { "type": "string" },
          "price":      { "type": "string" },
          "inventory":  { "type": "integer" }
        }
      }
    },
    "delivery": {
      "type": "object",
      "properties": {
        "method":   { "type": "string", "enum": ["download", "api-key", "nft-mint", "wallet-grant"] },
        "instant": { "type": "boolean", "default": true },
        "license":  { "type": "string" }
      }
    },
    "media":              { "type": "array", "items": { "type": "string", "format": "uri" } },
    "pqc_signature":      { "type": "string", "description": "ML-DSA signature over the canonical product JSON — catalog tamper-evidence" },
    "attestation":        { "type": "string", "description": "IPFS CID of the NFT Vault ZK-proof attestation, for doctrine-nft items" },
    "metadata":           { "type": "object", "additionalProperties": true }
  }
}
```

**Example instance** (served at `/products/ci-pqc-spine-audit.json`):

```json
{
  "id": "ci-pqc-spine-audit",
  "sku": "PQC-AUDIT-001",
  "name": "PQC Spine Migration Audit — ML-KEM/ML-DSA Readiness Report",
  "description": "Full cryptographic posture audit of a target system's post-quantum migration: key encapsulation, signature lattice hygiene, entropy sources, and downgrade-risk matrix. Delivered as signed PDF plus machine-readable findings JSON.",
  "url": "https://codeximmortal.com/products/ci-pqc-spine-audit",
  "price": "$49.00",
  "currency": "USD",
  "availability": "in_stock",
  "inventory": 999,
  "category": "pqc-audit",
  "delivery": { "method": "download", "instant": true, "license": "single-organization" },
  "offer_terms": "72-hour SLA from order to report delivery",
  "pqc_signature": "mldsa:...",
  "metadata": { "includes": ["findings.json", "signed-report.pdf", "remediation-playbook"] }
}
```

### 2.4 Cart object

```json
{
  "$id": "https://codeximmortal.com/contracts/schemas/cart.schema.json",
  "type": "object",
  "required": ["cart_id", "items", "totals", "expires_at"],
  "properties": {
    "cart_id":    { "type": "string", "format": "uuid" },
    "items": {
      "type": "array",
      "minItems": 1,
      "items": {
        "type": "object",
        "required": ["product_id", "quantity", "unit_price"],
        "properties": {
          "product_id": { "type": "string" },
          "variant_id": { "type": "string" },
          "quantity":   { "type": "integer", "minimum": 1 },
          "unit_price": { "type": "string" }
        }
      }
    },
    "totals": {
      "type": "object",
      "required": ["subtotal", "total", "currency"],
      "properties": {
        "subtotal": { "type": "string" },
        "tax":      { "type": "string" },
        "fees":     { "type": "string" },
        "total":    { "type": "string" },
        "currency": { "type": "string" }
      }
    },
    "expires_at": { "type": "string", "format": "date-time" },
    "payment_options": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {
          "rail":    { "type": "string", "enum": ["x402", "ap2-card"] },
          "asset":   { "type": "string" },
          "network": { "type": "string" }
        }
      }
    }
  }
}
```

### 2.5 Purchase / Order object (receipt)

```json
{
  "$id": "https://codeximmortal.com/contracts/schemas/purchase.schema.json",
  "type": "object",
  "required": ["order_id", "cart_id", "status", "total", "settled_at"],
  "properties": {
    "order_id":   { "type": "string" },
    "cart_id":    { "type": "string" },
    "status":     { "type": "string", "enum": ["pending", "settled", "failed", "refunded", "expired"] },
    "total":      { "type": "string" },
    "settled_at": { "type": "string", "format": "date-time" },
    "payment": {
      "type": "object",
      "properties": {
        "rail":            { "type": "string", "enum": ["x402", "ap2-card"] },
        "tx_hash":         { "type": "string" },
        "payment_intent":  { "type": "string" },
        "mandate_refs":    { "type": "array", "items": { "type": "string" } }
      }
    },
    "fulfillment": {
      "type": "object",
      "properties": {
        "download_urls": { "type": "array", "items": { "type": "string", "format": "uri" } },
        "api_keys":      { "type": "array", "items": { "type": "string" } },
        "nft_token_id":  { "type": "string" },
        "attestation_cid": { "type": "string" }
      }
    },
    "audit": {
      "type": "object",
      "properties": {
        "intent_mandate_id":  { "type": "string" },
        "cart_mandate_id":    { "type": "string" },
        "payment_mandate_id": { "type": "string" },
        "signature":          { "type": "string" }
      }
    }
  }
}
```

### 2.6 JSON-LD fallback (Agent SEO)

Every HTML product page embeds `schema.org/Product` with `offers` (price, priceCurrency, availability) so non-protocol agents and LLM crawlers that scrape rather than fetch feeds still resolve the catalog.

---

## 3. HTTP 402 / x402 — Programmatic Micro-Transaction Flow

x402 activates the reserved `402 Payment Required` status code as the negotiation primitive for machine payments. codeximmortal.com uses it for all sub-$10 autonomous purchases (API credits, OSINT feed pulls, per-call agent access), settling in USDC on Base (`eip155:8453`).

### 3.1 Wire protocol (x402 V2 headers)

| Header | Direction | Payload |
|---|---|---|
| `PAYMENT-REQUIRED` | server → client | Base64 JSON `PaymentRequired` |
| `PAYMENT-SIGNATURE` | client → server | Base64 JSON `PaymentPayload` |
| `PAYMENT-RESPONSE` | server → client | Base64 JSON `SettlementResponse` |

### 3.2 Sequence

```
1. Agent ── GET /api/osint/report?target=... (no payment) ──▶ Server
2. Server ── 402 + PAYMENT-REQUIRED (paymentRequirements[]) ──▶ Agent
3. Agent picks a requirement (scheme=exact, USDC, Base),
   signs an EIP-3009 transfer through its wallet
4. Agent ── GET + PAYMENT-SIGNATURE (PaymentPayload) ────────▶ Server
5. Server ── /verify (facilitator) ──▶ CDP facilitator
6. Server ── /settle (facilitator)  ──▶ onchain transfer executed
7. Server ── 200 + PAYMENT-RESPONSE (SettlementResponse) ───▶ Agent
8. Server records PaymentIntent via Stripe transaction_verification
9. Audit event appended (signed); fulfillment delivered in same response
```

### 3.3 `PaymentRequired` body (decoded)

```json
{
  "x402Version": 2,
  "error": null,
  "paymentRequirements": [
    {
      "scheme": "exact",
      "network": "eip155:8453",
      "maxAmountRequired": "10000",
      "resource": "https://codeximmortal.com/api/osint/report",
      "description": "OSINT fusion report — single target",
      "mimeType": "application/json",
      "payTo": "0x<STRIPE_DEPOSIT_ADDRESS>",
      "maxSlippage": 100,
      "asset": "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913",
      "assetType": {"scale": 6, "symbol": "USDC"}
    }
  ]
}
```

`maxAmountRequired` is in atomic units — 10000 = $0.01 at 6-decimal USDC scale. Schemes: `exact` and `upto` settle onchain in the same round trip; `batch-settlement` confirms authorization up front and redeems later.

### 3.4 Server middleware (FastAPI, `revenue_rails/x402_gateway.py`)

```python
from fastapi import Request, Response, HTTPException
from x402 import PaymentMiddleware  # Coinbase x402 Python SDK
import os, stripe

stripe_client = stripe.Stripe(os.environ["STRIPE_SECRET_KEY"])

PRICING = {
    "GET /api/osint/report":   "$0.05",
    "GET /api/mesh/status":    "$0.01",
    "POST /api/agent/register": "$0.10",
    "GET /api/doctrine/verify": "$0.001",
}

app = FastAPI()
app.add_middleware(
    PaymentMiddleware,
    pricing=PRICING,
    pay_to_address=os.environ["DEPOSIT_ADDRESS"],       # Stripe crypto deposit addr
    network="eip155:8453",                              # Base mainnet
    facilitator_url=os.environ["CDP_FACILITATOR_URL"],
)

@app.middleware("http")
async def record_settlement(request: Request, call_next):
    response = await call_next(request)
    settled = getattr(request.state, "x402_settled", None)
    if settled and settled.get("success"):
        tx_hash = settled["transaction"]
        cents = round(int(settled["amount"]) / 10_000)   # atomic USDC -> cents
        stripe_client.payment_intents.create(
            amount=cents,
            currency="usd",
            confirm=True,
            payment_method_data={"type": "crypto"},
            allowed_payment_method_types=["crypto"],
            payment_method_options={"crypto": {
                "mode": "transaction_verification",
                "transaction_verification_options": {
                    "network": "base",
                    "transaction_hash": tx_hash,
                },
            }},
            idempotency_key=tx_hash,
        )
    return response
```

### 3.5 Operational rules

- **Idempotency:** every settlement recorded once, keyed on `tx_hash` (Stripe idempotency key) and in the local `revenue_rails` ledger.
- **Rate caps:** per-agent spend ceilings enforced pre-402 (see AP2 open payment mandate, §4.3).
- **Test path:** Base Sepolia (`eip155:84532`) + public test facilitator `https://x402.org/facilitator` + Circle faucet — wire this behind `PAYMENT_ENV=testnet` in `.env.example`.
- **Cards alongside stablecoins:** card-carrying agents route through Stripe's Machine Payments Protocol surface; both rails converge on the same order ledger.

---

## 4. AP2 — Google Agent Payments Protocol Mandate Structure

AP2 anchors agentic payments in deterministic, non-repudiable proof of user intent using Verifiable Digital Credentials (VDCs) — tamper-evident, signed objects chained into an audit trail. It is payment-rail agnostic (cards, stablecoins, real-time transfers) and operates as an A2A extension with MCP tool bindings. Google donated AP2 to the FIDO Alliance (April 2026); v0.2 adds "Human Not Present" payments for fully autonomous execution, and Mastercard's Verifiable Intent standard is an AP2-compatible extension.

### 4.1 Roles

| Role | codeximmortal.com implementation |
|---|---|
| User | Buyer delegating purchase authority |
| User Agent | Shopping agent (third-party or MN-NET EXECUTOR) |
| Merchant | codeximmortal.com |
| Merchant Agent | `agent-store` checkout service |
| Credential Provider | Issues/signs VDCs binding user ↔ agent |
| Payment Processor | Stripe (cards) / CDP facilitator (x402) |

### 4.2 Mandate lifecycle (two stages each)

- **Checkout Mandate** (shared with the merchant)
  - **Open:** user's constraints and goals before a cart is finalized — e.g., "buy any playbook license under $50, before Friday."
  - **Closed:** authorization for a specific, finalized cart — exact items, exact price.
- **Payment Mandate** (shared with credential provider, networks, merchant PSP)
  - **Open:** payment constraints — budget ceiling, allowed instruments, validity window.
  - **Closed:** authorization of a specific amount bound to the finalized checkout.

### 4.3 Open Checkout Mandate — `contracts/mandates/checkout-open.schema.json`

```json
{
  "$id": "https://codeximmortal.com/contracts/mandates/checkout-open.schema.json",
  "type": "object",
  "required": ["mandate_id", "type", "issuer", "subject", "issued_at", "constraints", "proof"],
  "properties": {
    "mandate_id": { "type": "string", "format": "uuid" },
    "type":       { "const": "checkout_open" },
    "issuer":     { "type": "string", "description": "DID of the user" },
    "subject":    { "type": "string", "description": "DID of the user agent" },
    "issued_at":  { "type": "string", "format": "date-time" },
    "expires_at": { "type": "string", "format": "date-time" },
    "constraints": {
      "type": "object",
      "required": ["max_total", "allowed_categories"],
      "properties": {
        "max_total":        { "type": "string", "pattern": "^\\$[0-9]+(\\.[0-9]{2})?$" },
        "max_items":        { "type": "integer" },
        "allowed_categories": { "type": "array", "items": { "type": "string" } },
        "allowed_skus":     { "type": "array", "items": { "type": "string" } },
        "valid_window":     { "type": "object", "properties": {
                              "not_before": {"type": "string"},
                              "not_after":  {"type": "string"} } },
        "require_rail":     { "type": "string", "enum": ["x402", "ap2-card", "any"] }
      }
    },
    "proof": {
      "type": "object",
      "required": ["alg", "signature", "signing_time"],
      "properties": {
        "alg":         { "type": "string", "enum": ["ML-DSA-65", "ES256", "Ed25519"] },
        "signature":   { "type": "string" },
        "signing_time": { "type": "string", "format": "date-time" },
        "revocation":  { "type": "string", "format": "uri" }
      }
    }
  }
}
```

### 4.4 Closed Checkout (Cart) Mandate

Adds a `cart_ref` binding:

```json
{
  "type": "checkout_closed",
  "cart_ref": "https://codeximmortal.com/carts/9f3c.../snapshot.json",
  "cart_hash": "sha256:...",
  "totals_snapshot": { "subtotal": "$49.00", "total": "$49.00", "currency": "USD" },
  "items_snapshot": [
    { "product_id": "ci-pqc-spine-audit", "quantity": 1, "unit_price": "$49.00" }
  ]
}
```

The `cart_hash` is what makes "what the user approved is what they pay" non-repudiable. The merchant re-computes the hash at settlement; any drift aborts the transaction.

### 4.5 Payment Mandate (open → closed)

- **Open:** `{ "type": "payment_open", "budget_max": "$250.00", "allowed_instruments": ["usdc-base", "card-****4242"], "velocity_limit": { "max_per_day": 20, "max_per_hour": 5 } }`
- **Closed:** `{ "type": "payment_closed", "checkout_mandate_id": "<uuid>", "amount": "$49.00", "instrument": "usdc-base", "settled_via": "x402|ap2-card" }`

### 4.6 End-to-end autonomous purchase (human-not-present)

```
1. User signs OPEN checkout mandate + OPEN payment mandate
   (constraints: mesh-access + playbook-license, ≤$60, expires 30d)
2. User Agent fetches /commerce.json → filters by constraint set
3. Agent POST /carts  {items:[ci-playbook-lockdown-01]}
4. Merchant Agent returns cart + totals + payment_options + cart_hash
5. Agent evaluates constraints (deterministic check, not LLM judgment)
6. Agent self-issues CLOSED checkout mandate under the open mandate's authority
   (AP2 v0.2 Human-Not-Present semantics)
7. Agent routes settlement:
   a. x402: 402 → PAYMENT-SIGNATURE → settled on Base, or
   b. card: AP2 closed payment mandate → Stripe PSP capture
8. Server verifies mandate chain + cart_hash before fulfillment
9. Fulfillment: signed download URLs / API key / NFT mint to buyer wallet
10. Full chain (intent → cart → payment → settlement) appended to audit trail,
    signed with the PQC spine; doctrine-nft items receive ERC-721 attestation
```

---

## 5. Module Map — commerceos repo

| Blueprint component | Repo location |
|---|---|
| AX schemas (feed, product, cart, purchase) | `contracts/schemas/` |
| AP2 mandate schemas + verification | `contracts/mandates/` |
| Catalog service, feed rendering | `products/` |
| Cart / checkout API | `agent-store/` |
| x402 middleware, Stripe recording, ledger | `revenue_rails/` |
| FastAPI wiring, policy engine | `commerceos/` |
| Validation cycles (schema, mandate chain, 402 flows) | `tests/`, `tests_api/` |
| This blueprint | `docs/architecture/AGENTIC_CHECKOUT_BLUEPRINT.md` |

## 6. Security Alignment

- Mandate signatures accept `ML-DSA-65` as a first-class proof algorithm — the checkout layer inherits the PQC spine, making AP2 audit trails post-quantum resistant ahead of FIDO's standardization track.
- Every settled order emits a signed audit event; `Shard Vault` archival of receipts (Shamir-split across IPFS/Arweave/Filecoin) is available as an optional flag per product category.
- `doctrine-nft` fulfillment mints ERC-721 on Base L2 with ZK-proof attestation, unifying the payment network (Base/USDC) and the attestation network.
- The `DRY_RUN` gate in `revenue_rails` stays the default: mandate-chain and 402 negotiation tests run end-to-end on Base Sepolia with the public test facilitator before any mainnet enablement.

## 7. Build Sequence

1. Land `contracts/schemas/*` + JSON Schema validation in CI (pure schema tests, no network).
2. Render `products/` as a static `commerce.json` feed; add JSON-LD to existing pages.
3. Implement `POST /carts` + cart snapshot hashing in `agent-store`.
4. Add x402 middleware on Base Sepolia with test facilitator; wire `PAYMENT_ENV` in `.env.example`.
5. Implement mandate chain verification (`checkout-open → checkout-closed → payment-closed`) as a pure function in `commerceos/policy.py`; unit-test drift rejection.
6. Add Stripe `transaction_verification` recording behind `DRY_RUN`.
7. Full `tests_api` cycle: agent card discovery → feed → cart → 402 settlement (testnet) → receipt → audit event.
8. Flip `PAYMENT_ENV=mainnet` only after the validation cycle reports green across three consecutive runs.
