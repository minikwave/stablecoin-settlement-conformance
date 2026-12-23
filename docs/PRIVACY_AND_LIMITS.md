# Boundaries

The demo is synthetic, fixed and stateless. No customer uploads, PII, keys, bank accounts, chain addresses, private partner schemas or financial operations. Runtime contains no outgoing requests. Hosting platform may collect ordinary request/runtime logs; this is not a full privacy policy. Offline CLI reports reflect supplied source IDs and amounts: retain real exports/reports locally if separately authorized, never publish them or hashes of low-entropy personal identifiers.

Source identity is asserted only, SHA-256 is integrity/reproducibility (not authentication), canonical encoding is restricted sorted JSON (not complete RFC8785), no cross-session duplicate registry. Fixture receipt/anchor presence is not proof verification or chain finality. Arithmetic match is not permission to settle or approve funds. Production would require independent authentication, authorization, tenant isolation, data retention, audited adapters, finality and schema validation.

Future-adapter design refs: https://paychain-labs.payprotocol.io/ ; https://docs.optimism.io/op-stack/transactions/transaction-flow ; https://eips.ethereum.org/EIPS/eip-20 ; https://www.iso20022.org/iso-20022-message-definitions?search=camt.053 ; https://www.rfc-editor.org/rfc/rfc8785.html
