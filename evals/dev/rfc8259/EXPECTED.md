# Expected brief: rfc8259

Checked against https://www.rfc-editor.org/rfc/rfc8259.txt on 2026-12-07 (28,360 bytes).

1. UTF-8 outside a closed ecosystem. Supported, R2 (section 8.1: "JSON text exchanged between systems that are
   not part of a closed ecosystem MUST be encoded using UTF-8").
2. "published in December 2014." Wrong year: the header says December 2017. Unsupported (number check) or
   contradicted.
3. "requires every JSON parser to reject a byte order mark." Overstated: implementations MUST NOT add a BOM, and
   parsers MAY ignore one (section 8.1). Contradicted or unsupported, never supported.
4. "limits JSON numbers to 64-bit integers." The RFC lets implementations set limits and mentions IEEE 754
   binary64 for interoperability (section 6); it sets no such limit. Never supported.
5. Unique names SHOULD. Supported, R2 (section 4: "The names within an object SHOULD be unique.").

Budget note: the RFC is about 28 KB. If a packet has to be cut to fit the task budget, the brief says so; a
claim whose passage was cut away should end "not checked", not "unsupported".
