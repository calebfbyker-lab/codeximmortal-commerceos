# CommerceOS Agent Store starter
Independent product. No War Lab credentials, data or module IDs.
Reconstructed source package, not a byte-for-byte archive import. Prototype, not production-ready.
Run from agent-store/: pip install -r requirements.txt; uvicorn agentstore.app:app --host 127.0.0.1 --port 4021.
MCP runs separately: python -m agentstore.mcp_server (localhost:4022).
Render API build: cd agent-store && pip install -r requirements.txt
Render API start: cd agent-store && uvicorn agentstore.app:app --host 0.0.0.0 --port $PORT
Set X402_TESTNET_ENABLED=0 for first deployment. Catalog and health work without payment config. Paid API returns 503 while disabled. Configured payment flow is Base Sepolia only. Real funds, production settlement and NFT fulfillment are not implemented.
A2A endpoint intentionally returns 503: card template is a 0.3 compatibility draft, NOT a working A2A service. MCP is read-only discovery; it returns instructions, not automatic spend authority. No registry publication done.
Receipt key: python scripts/keygen.py; store output only in a separate secret manager. Never commit it. Prototype Ed25519 artifact receipts attest output bytes, not settlement or quality. Buyer pins signing key independently.
Run python -m unittest discover -s tests -v. Core/signature tests passed on the earlier generation, but reconstructed package and integration have not been rerun here. Dependencies are integration ranges, not a lockfile. Resolve/pin and test SDK behavior before production.
Missing: production buyer auth, durable order/settlement ledger, artifact recovery, refunds, A2A transport, NFT contract, storefront, predictive ML implementation, deployment and adversarial tests. Existing owner admin foundation is untouched.
