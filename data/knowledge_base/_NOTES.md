# Knowledge Base Notes

These notes are for the team. Ingestion must skip files whose names start with `_`.

## Sources

| Key | Original (Arabic) | Pages |
|---|---|---|
| `admission_faq` | `data/Admission.pdf`: admission fair FAQ, minimum scores dated 2023-2024 | 10 |
| `fee_brochure_2026_2027` | `data/AAST Arabic Fees 2026-2027.pdf`: official fee brochure | 8 |
| `additional_details_2026_12` | `data/AAST Egypt admission additional details.pdf`: English summary compiled 11 December 2026 from AASTMT pages and fee sheets (not an official document) | 9 |

The English files were translated and reorganized with an AI assistant. The Arabic originals are authoritative. The files were checked against them with AI assistance in December 2026; there was no separate line-by-line human review.

Seif confirmed there is permission to publish the admission FAQ content.

## Conflicts: removed FAQ statements

Where the sources disagreed, the 2026-2027 brochure was kept.

| Topic | Removed (FAQ) |
|---|---|
| Application fee | 200 USD or 1800 EGP |
| Exchange rate | 16.30 EGP, and the 16,300 EGP deposit figure based on it |
| Annual tuition increase | 100 USD |
| Early payment | 5% until end of July; refundable with 25% deducted |
| Refunds | Deposit date of 15 August; full tuition refund until week 3 |
| Supporting countries | Syrians with an Egyptian certificate counted among them |
| Fee category question | "Ask admissions staff" (the brochure gives the score bands) |
| Excellence discounts | "No discounts for high scores when applying" |
| 10% high score grant | FAQ wording (the brochure's conditions are used) |
| Combining discounts | "Any two discounts can be combined"; discounts applying beyond credit hours |
| Discount eligibility | "Regulatory discounts apply to Egyptians only" |
| Accreditation fees | "No extra fees" (the brochure lists ranking and classification fees) |
| Engineering and CS pricing | "Highest priced in category C" |
| Northampton fees | 500 USD per term, 5000 USD total |
| Partner universities | The photographed partner table |
| IGCSE grades | AS grade D allowed (clashes with the minimum grade C) |
| Thanaweya documents | Military form 2 for new applicants (the brochure lists it for transfers) |

## Outdated or weak content from the additional details file

All of it is included. These parts are labeled in the documents and should be checked in testing:

- 2024-2025 partner prices and scholarship rules (`international_programs.md`, `discounts.md`).
- University rankings, which are not from an official source (`about_aast.md`).

## Interpretation: Engineering tuition at Alamein

The brochure's general table (page 3) has no Alamein price for Engineering. The only one is in the dual-degree table (page 4, University of Lancashire): 5810 USD (Egypt/Sudan) and 6455 USD (other countries), plus 550 USD a semester. Alamein Engineering also has a single score band (page 6). On 15 December 2026 Seif decided to present 5810 / 6455 as the Alamein Engineering price. Not confirmed with AASTMT: the brochure does not say whether the program can be taken without the dual degree.

## Still needs confirmation

- Management tuition at Alamein (Egypt/Sudan): the brochure gives 5500 USD only for the dual degrees with Hull and ESTIAM (page 4), and no Alamein price in the general table (page 3). The assistant uses the general table.
- Aswan tuition currency: the source says EGP, but the amounts look like USD. Its score thresholds are unreliable.
- Engineering study length: five years in the additional details, four in the FAQ.
- English placement test: the additional details (CEPT) differ from the FAQ's score bands.
- Transfer grades: the additional details require C or higher; the FAQ accepts "Pass" from government universities.
- IGCSE subject requirements (FAQ question 41): the source text is hard to read.
- Discount percentages that appear only in the FAQ, including what amount the 40% and 20% apply to.
- The 1000 USD deposit amount, which appears only in the FAQ.
- Minimum scores are from 2023-2024.
- Tuition price for Archaeology and Cultural Heritage is missing from the brochure; only the Aswan figures exist.
- Whether Aswan's separate fees and discounts replace the brochure's for that branch.
- Whether "Sheraton" (FAQ) and "Heliopolis" (additional details) are the same branch.
- The deadlines in the brochure are for the 2026-2027 intake and have passed.
