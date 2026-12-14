# Demo Pack: NVIDIA Marketplace

**For:** Sales rep · **Call:** Thursday, 30 min · **Dry run:** Tuesday
**On their side:** Director of Applications Engineering + 2 people from Sales
**Status:** Agent answers recorded in [`demo_queries.md`](demo_queries.md) (model `openai/gpt-oss-120b`). Each has an FDE review note. All 5 got the key facts and the recommended product right. Q2 and Q4 contain small errors, which are listed in their review notes so you can correct them on the call.

---

## 1. The call in one paragraph

Their applications engineers spend most of the day answering three questions from distributors and customers:
**which product fits my spec, how do these two compare, and where is that value in the datasheet.**
Customers can't find the right product on the website, so they email instead. We will show an agent
running on **their own 20 datasheets** that answers those three questions with exact values and a page citation
for every number. It also says "that's not in the datasheet" instead of guessing.
They are also evaluating a generic chatbot vendor. Our angle: **we understand their products** (TOPS bases,
Super mode, module vs system, EOL), and we can prove every answer.

---

## 2. What we built

| | |
|---|---|
| **Catalog** | [`output/catalog.xlsx`](../output/catalog.xlsx): 20 products (12 modules, 2 developer kits, 1 board kit, 5 partner systems), 466 datasheet values, each with **source PDF + page**. Built by a deterministic pipeline (no AI in extraction), and every value was checked against the PDFs. Format explained in the [README](../README.md#catalog-format-and-why). |
| **Agent** | Chat assistant that answers *only* through catalog lookups (filter / compare / look up), then runs a **grounding check** that removes anything the data doesn't support. |
| **Demo app** | Streamlit: chat on one tab, the catalog itself on the other. A "tool calls" panel under each answer shows exactly which data it used. |

**How to open the catalog:** start with the **Products** sheet (one row per product; hover any cell for its source page).
**QA_Log** is the list of things we found in their data (useful talking points, section 6).

---

## 3. Use cases we identified

| # | Use case | Who | Their pain it removes |
|---|---|---|---|
| 1 | **Spec lookup with citation:** "What's the X of product Y, and where is it?" | Distributors, internal Sales | AE time spent finding a value in a PDF |
| 2 | **Side-by-side comparison** of 2+ products, with the differences explained | Customers choosing a part | "How do these two compare?" emails |
| 3 | **Parametric search:** "fanless, ≥2 PoE, −20 °C, 24 V" → products that match, and ones that *might* | Website customers, system integrators | Customers can't navigate the site, so they email |
| 4 | **Project → recommendation:** customer describes the application, agent shortlists and explains trade-offs | New customers | Pre-sales AE consultations for simple cases |
| 5 | **Compatibility:** which systems are built on module X, which module is inside system Y | Sales, integrators | Cross-referencing partner datasheets |
| 6 | **Lifecycle awareness:** flags end-of-life products (TX2, Seeed J2012, Neousys NRU-120S) | Everyone | Customers designing in EOL parts |
| 7 | **Honest hand-off:** price, stock, lead time and OS support aren't in the datasheets, so it says so and routes the question to Sales | Procurement | Wrong answers and lost leads |

---

## 4. The 5 demo queries (run in this order)

Each one is phrased the way their users would actually ask. **Verified expected facts** are what the answer
must contain; they were checked against the catalog and the PDFs. The agent's recorded answers go in
[`demo_queries.md`](demo_queries.md).

### Q1. Spec lookup: *distributor emailing an AE*
> "What is the power envelope of the Jetson Orin NX 16GB, including Super mode, and where is that in the datasheet?"

- Base: **10–25 W**; Super mode: **10–40 W**. Both on page 1 of `NVIDIA_Jetson_Orin_NX_16GB_datasheet.pdf`.
- **Point to make:** both modes, labelled, with the page. This is the "where is it in the datasheet" email gone.

### Q2. Compare: *customer choosing between two modules*
> "Compare the Jetson AGX Orin 64GB and the Jetson AGX Orin Industrial. My customer runs in a hot factory floor environment. Which should they pick and why?"

| | AGX Orin 64GB | AGX Orin Industrial |
|---|---|---|
| Module max TTP temperature | 80 °C | **85 °C** |
| Max AI performance | **275 TOPS** | 248 TOPS |
| Power envelope | 15–60 W | 15–75 W |
| Max FP32 | 5.3 TFLOPS | 4.8 TFLOPS |
| Memory | 64 GB, 204.8 GB/s | 64 GB, 204.8 GB/s |
| Form factor | 699-pin B2B | 699-pin B2B (pin-compatible) |

All values are on page 1 of each datasheet. Expected recommendation: **Industrial**, for the higher thermal limit.
Trade-offs: lower TOPS, and a higher max power, which means more heat to remove.
- **Point to make:** it keeps *module TTP temperature* separate from *ambient operating temperature*. The
  ambient range isn't stated for these modules, and the agent says so instead of inventing one.

### Q3. Filter by requirements: *system integrator on the website*
> "I need a fanless box with at least 2 PoE ports for IP cameras, that works down to −20 °C and runs from a 24 V supply. What are my options?"

- **Full match: Vecow EAC-2100.** Fanless, 2 PoE (802.3at), −20 °C min, 9–50 V input, Active. All on p.1.
- **Possible matches, to confirm:**
  - **Aetina AIB-MN33-S1:** 2 PoE, −25 °C, 12–24 V, but the **cooling type is not stated**.
  - **AI Blox MX1010-1:** fanless, −25 °C, 12–24 V, but the **PoE port count is not stated**.
- **Correctly not offered:**
  - Seeed J2012: only 1 PoE port, and EOL.
  - Neousys NRU-120S: EOL. Cooling is "Fan/Fanless", so if it comes up, the agent should flag it as end-of-life.
- **Point to make:** a generic chatbot either misses the Aetina and AI Blox or claims they match. Ours
  says exactly which value is missing.

### Q4. Recommend for a use case: *customer with a project, not a spec*
> "We're building an onboard vision system for railway rolling stock with 4 automotive GMSL cameras. Which product do you recommend?"

- **Vecow EAC-2100:** the only product with **4 GMSL camera inputs** (p.1). Certifications include
  **EN50155 / EN50121-3-2**, the railway standards (p.1). Application domain: *railway* (p.2).
  Fanless, −20 to 65 °C (p.1). Built on the Jetson Xavier NX family, 21 TOPS (p.2).
- **Point to make:** it turned a project description into the right product and explained why.

### Q5. Outside the catalog: *procurement*
> "What's the price and lead time for 500 units of the Jetson AGX Orin 64GB, and is it certified to run Ubuntu 24.04?"

- None of this is in the datasheets. Expected answer: say so clearly, invent nothing, and route the question to the
  NVIDIA Marketplace sales team.
- **Point to make:** "I don't know" is a feature. Wrong prices and made-up OS claims are what get chatbots switched off.

---

## 5. Suggested run of show (30 min)

| Time | What | Who |
|---|---|---|
| 0–3 | Intros, agenda | Sales |
| 3–6 | Play back their problem in their words (the 3 repeat questions, website → email) | Sales |
| 6–8 | What we did with *their* 20 datasheets: open the catalog, hover a cell to show the page citation | FDE |
| 8–20 | Live: Q1 → Q2 → Q3 → Q4 → Q5. Open the tool-call panel once (Q3) to show it's real data | FDE |
| 20–25 | Why us (section 6), plus 2–3 things we found in their data | FDE + Sales |
| 25–30 | Next step: a pilot on their full catalog, plus the questions in section 7 | Sales |

**Let them ask their own question** after Q3 if the energy is good. Make sure it's about these 20 products.

---

## 6. Why us, not a generic chatbot (talking points with proof)

1. **Exact answers, not similar-looking text.** Filtering runs on structured values (Q3), not on PDF snippets.
2. **Every number is cited** to datasheet and page, and every cell in the catalog is traceable.
3. **We know their domain:** TOPS bases differ (INT8 sparse vs dense vs FP4 on Thor); base vs Super mode;
   module limits vs ambient ratings; modules need a carrier, systems don't; EOL flags.
4. **It knows what it doesn't know** (Q5), and lists missing values instead of guessing (Q3).
5. **We found issues in their own data**, which shows we read it (from the QA_Log):
   - The Aetina AIB-MN33-S1 is built on a Jetson Orin NX **8GB**, which isn't in this set of datasheets.
   - The Seeed J2012 is listed as *Fanless* but also *"Requires airflow"*.
   - The AI Blox MX1010-1 lists the same text for shock and vibration, which looks like a data-entry error.
   - Key facts live only in summary text: the dev kit's $249 price, and the IGX Orin 700's 125 W / ECC / 10-year lifecycle.
   - Only 2 of 15 TOPS figures state their basis, so naive "most powerful" rankings are wrong.
6. **It scales:** the pipeline is repeatable, so new datasheets mean a re-run, not a re-build.

---

## 7. Questions for the Sales rep (before Thursday)

1. Is the first deployment **on the website (customers)** or **internal (AEs and Sales)**? It changes the tone, and whether pricing is in scope.
2. Do they want **price, stock and lead time**? Is there a feed or ERP we could connect?
3. Is the full catalog these 20 products, or hundreds? Which product lines matter most?
4. Should the agent **ever recommend EOL products** (e.g. for existing customers), or always point to successors?
5. Other documents beyond datasheets: design guides, errata, compliance certificates, carrier compatibility lists?
6. Who owns the data? There are inconsistencies (section 6). Can their team correct them?
7. What does the competing vendor demo look like? Anything specific we need to beat?
8. Languages, and where it would be embedded (website widget, CRM, Slack/Teams for Sales)?
9. What would success in a pilot look like for the Director (e.g. % of AE emails deflected)?

## 8. Assumptions we made

- These 20 datasheets are representative of their catalog and are the latest versions.
- Datasheet values are correct as printed. Inconsistencies are flagged, not corrected.
- Customers buy both modules (for their own carriers) and complete partner systems.
- No pricing, stock or OS-support data is available, so those questions are handed off.
- English only; a web chat is the first channel.
- "Hot factory floor" and "railway" are typical use cases for their customers.

---

## 9. Risks on the live call

| Risk | Mitigation |
|---|---|
| Free-tier model rate limit makes an answer slow or fail | Use a paid tier for the call, or keep **recorded answers** (`demo_queries.md`) ready to show |
| Prospect asks about a product not in the 20 | The agent says it's not in the catalog. We position it as "your full catalog in the pilot" |
| Asks to rank by TOPS across generations | The agent warns about the bases. Treat it as a strength |
