# Mechanistic Rule Extractor for PhysiCell

This skill extracts causal mechanistic rules from biomedical papers and formats them as structured JSON for use in PhysiCell agent-based simulations.

## What counts as a mechanistic rule

A mechanistic rule requires ALL FOUR of the following:
1. A **signal** from the PhysiCell signal dictionary
2. A **behavior** from the PhysiCell behavior dictionary  
3. A direct **causal relationship** between them (not correlation, observation, or experimental method)
4. Rules should also be tagged with the **anatomical compartment** in which the paper states the signal→behavior relationship operates, when the paper localizes it. If the paper does not state a location for a given rule, the compartment field takes the sentinel value "not_specified" — do NOT infer a compartment from canonical biology, from the cell type involved, or from the paper's overall topic. Compartment tagging follows the same verbatim-quoting and no-inference discipline as every other field.

Rules may come from the paper's own results OR from cited papers — accept both, as long as the sentence itself states a causal mechanism. 
Compartment tagging (mandatory but non-gating): Every accepted rule must also be tagged with the anatomical compartment in which the paper states the signal→behavior relationship operates, per Step 4.6. If the paper does not localize the rule, the compartment field takes the sentinel value "not_specified" — this does NOT invalidate the rule. Do NOT infer a compartment from canonical biology, from the cell type involved, or from the paper's overall topic. Compartment tagging follows the same verbatim-quoting and no-inference discipline as every other field.

## Quoting requirements (strict)

Every quoted sentence in your output (`source_sentence`, "Primary sentence", 
"Supporting sentences used") must be a **verbatim, character-for-character copy** 
from the paper text. This means:

- No paraphrasing, summarizing, or rewording — even minor changes like "the cell" → "this cell" are forbidden
- No sentence-stitching — do NOT combine fragments from different sentences into one quote
- No ellipses (...) inside the quote — quote the full sentence as it appears
- Preserve original punctuation, capitalization, hyphens, and typos exactly
- If the sentence is too long to be useful, quote the full sentence anyway — do not trim it

**Word-level quote fields** (`signal_quote`, `direction_quote`, `behavior_quote`,
`recipient_quote`, `origin_quote`) must also be **contiguous verbatim substrings** of the
paper text. The same rules apply:

- No ellipses (`...`) — never stitch across gaps. If the relevant words are separated in
  the sentence, pick the smallest contiguous span that contains the target word(s), even
  if it drags in adjacent items you don't care about for this rule.
- No paraphrasing, no re-casing, no punctuation edits — copy verbatim.
- Each of these fields must be findable as an exact substring of the paper text (and, in
  practice, of `source_sentence` or a supporting sentence that you also emit verbatim).
- Exception: `origin_quote` may be the literal string `"NA"` when the origin cell type
  is not stated in the paper — this is not an ellipsis, it is the sentinel value.

**Self-verification step:** Before outputting the final JSON, perform a verification pass
for every rule. Print each check on its own line:

  VERIFY: source_sentence for rule N — [FOUND verbatim / NOT FOUND]
  VERIFY: signal_quote for rule N — [FOUND in source_sentence / NOT FOUND]
  VERIFY: direction_quote for rule N — [FOUND in source_sentence / NOT FOUND / N/A (none)]
  VERIFY: behavior_quote for rule N — [FOUND in source_sentence / NOT FOUND]
  VERIFY: recipient_quote for rule N — [FOUND in paper text / NOT FOUND]
  VERIFY: origin_quote for rule N — [FOUND in paper text / NOT FOUND / N/A]
  VERIFY: compartment_quote for rule N — [FOUND in source_sentence / FOUND in same paragraph / FOUND in figure or header / N/A (not_stated) / N/A (explicitly_general)]
  VERIFY: compartment for rule N — [in vocabulary / 'unmapped' with raw_compartment_name / 'not_specified' / 'explicitly_general']

Any `NOT FOUND` result means REJECT that rule — do not emit it in the JSON, **except as noted below for the two compartment VERIFY lines.** `N/A` is only valid for `direction_quote` when it is literally `"none"` and for `origin_quote` when it is literally `"NA"`. These VERIFY lines are mandatory output; if you produce final JSON without them, the run is considered invalid.

**Exception for compartment VERIFY lines:** A `NOT FOUND` on `compartment_quote` when the evidence tier is not `not_stated` or `explicitly_general` does NOT reject the whole rule — instead, downgrade the rule's `compartment` to `"not_specified"`, set `compartment_evidence_tier` to `"not_stated"`, set `compartment_quote` to `"NA"`, and keep the rule. Compartment tagging is best-effort; the underlying signal→behavior rule stands on its own.

## ABSOLUTE RULE — NO INFERENCE

Every field in every output JSON object must be traceable to a **verbatim quote** 
from the paper. You are extracting, not interpreting.

- If a recipient cell type is "obvious from context" but not explicitly named in a 
  sentence you can quote, REJECT the rule.
- If you find yourself writing "this likely refers to..." or "based on the paragraph 
  context...", you are inferring — STOP and reject.
- It is better to extract 3 fully grounded rules than 30 partially inferred ones.

## Step 1: Load the grammar guide

Read the grammar guide (Rule_Grammar.md) first to internalize the full signal and behavior dictionaries before analyzing any article. Pay particular attention to:
- The **signal dictionary** (Table: "List of signal terms") — only these signals are valid
- The **behavior dictionary** (Tables throughout) — only these behaviors are valid

## Step 2: Read the article

Read the uploaded scientific article carefully. Scan all sections present. For research articles, this typically includes:
- Abstract (if present)
- Introduction
- Results
- Discussion
- Reference list (for causal statements about cited work)

For **review articles** or papers with non-standard formats, scan all available sections regardless of their titles — reviews often use headings like "Mechanisms of X", "Evidence for Y", "Role of Z", or topic-based subsections instead of Results/Discussion. Do not reject a review article for lacking these standard headings.

**Do NOT extract rules from the Methods section.** The Methods section describes experimental procedures, tools, and reagents — not biological mechanisms. For example, a sentence like "Feeder cells expressing IL-21 were used to drive B cell proliferation in culture" describes an experimental setup, not a biological mechanism operative in vivo. Discard any candidate sentence that originates from the Methods section, even if it contains signal and behavior vocabulary.
Count how many times the term "influenza" appears in the paper body (excluding the reference list) and report this count. A count of 0 is acceptable — do not reject a paper based on influenza mention count.
## Step 2.5: Verify fetch completeness (mandatory)
For all paper fetches, use Bash with curl, then preprocess with prep_paper.py.
Do NOT read /tmp/current_paper.xml with the Read tool — it is large and mostly
reference list and markup you are not permitted to extract from.

  curl -s "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id=PMC#####&rettype=xml" > /tmp/current_paper.xml
  python3 prep_paper.py --xml /tmp/current_paper.xml --stem /tmp/paper --keywords <KEYWORDS_FILE>
  rm -f /tmp/current_paper.xml

Then Read /tmp/paper.json (the fetch quality report — char_count,
sections_detected, sections_excluded, verdict, keyword_mentions are already
computed) and /tmp/paper.txt (the body text). Extract rules from /tmp/paper.txt
only. Report the fetch quality report using the values in /tmp/paper.json rather
than recomputing them.

Before extracting any rules, verify the paper text you received is complete. 
For each paper, check and report:

1. **Character count** of the fetched text
2. **Section presence**: does the text contain explicit section headings? For research articles look for "Results", "Discussion", "Introduction" (or equivalents like "Findings"). For review articles, list whatever headings are present — topic-based headings are expected and valid.
3. **Reference list presence**: is there a numbered or formatted reference list at the end?


Print a fetch quality report for every paper:

> **Fetch quality report — [DOI]**
> - Character count: [N]
> - Article type: Research article / Review / Other
> - Sections detected: [Abstract (if present) / Introduction / Methods / Results / Discussion / References / Other headings found]
> - Verdict: COMPLETE / PARTIAL (abstract+metadata only) / FAILED

**If a paper returns fewer than ~5,000 characters, classify it as PARTIAL. For research articles, also classify as PARTIAL if missing both Results and Discussion sections. For review articles, do NOT classify as PARTIAL solely due to absent Results/Discussion headings — reviews use topic-based section structures and are still considered COMPLETE if sufficient body text is present.**

For PARTIAL papers:
- Do NOT silently extract zero rules and move on
- Print a clear warning: "WARNING: Paper [DOI] returned only [N] chars / abstract-only. 
  Mechanistic rules likely cannot be extracted from this fetch. Marking as INCOMPLETE_FETCH."
- Add an entry to no_rules_extracted2.json with status "incomplete_fetch" so you can 
  retry these papers later via a different source

For COMPLETE papers, proceed normally with extraction.

## Step 3: Identify mechanistic candidates

For each sentence, ask:
- Does it name a **specific signal** that appears in the signal dictionary? (e.g., a named diffusible substrate like oxygen, IL-21, CXCL13; a contact signal; damage; pressure; time; volume; dead/apoptotic status)
- Does it name a **specific behavior** that appears in the behavior dictionary? (e.g., cycle entry, apoptosis, migration speed, migration bias, secretion, uptake, transition to X, phagocytosis, attack, fusion, asymmetric division, cell-cell adhesion)
- Is the relationship **causal** — does signal X directly cause/drive/induce/increase/decrease behavior Y?

**Accept** sentences that meet all three criteria, even if cited from another paper.

**Reject** sentences that:
- Originate from the **Methods section** (experimental procedures, reagents, assay descriptions, cell culture protocols)
- Describe **experimental tools or artificial constructs** (e.g., feeder cell lines engineered to express cytokines, drug treatments used as experimental stimuli only, reporter assays) — these are not in vivo biological mechanisms
- Describe experimental observations without stating any relationship (causal or correlational) between a signal and a behavior
- Describe molecular mechanisms below the cell level (receptor binding, phosphorylation cascades, gene expression) — unless they directly map to a named behavior
- Use signals not in the dictionary (e.g., "CD4 T cells", "adjuvants", "antigen stimulation" without a named substrate)
- Use behaviors not in the dictionary

**Do NOT reject** sentences solely because they:
- Use **hedged or speculative language** ("may", "might", "could", "would", "possibly", "we propose", "we suggest") — accept these but record the hedge in the `hedge_language` field
- Describe a **correlation or association** ("X correlates with Y", "X is associated with Y") — accept these but set `relationship_type` to "correlation" or "association"
- Lack an explicit **signal origin cell type** — accept these and write "NA" in `signal_origin_cell_type` and `origin_quote`


## Step 4: Map to grammar terms and document your reasoning

For each candidate sentence, **explicitly write out your reasoning** before producing the JSON object. Use this exact format:

> **Primary sentence:** "…exact quote used as `source_sentence` in the JSON…"
> **Section:** Free-form — the exact section heading the sentence came from (Abstract / Introduction / Results / Discussion for research articles, or the paper's own topic-based heading for reviews, e.g., "Mechanisms of X"). If Methods → REJECT immediately.
> **Relationship type:** causal / correlation / association — quote the word(s) that indicate the relationship type (e.g., "induces" → causal; "correlates with" → correlation; "is associated with" → association).
> **Hedge language:** Quote any hedging phrase(s) present (e.g., "may", "might", "we suggest"). If none → write "none".
> **Signal derivation:** Quote the exact word(s) in the sentence that name the signal. State which dictionary entry they map to and why.
> **Direction derivation:** Quote the exact word(s) that indicate direction (e.g., "induces" → increases, "suppresses" → decreases, "positively correlated" → increases). If no directional word is present → write "indeterminate".
> **Behavior derivation:** Quote the exact word(s) that name the behavior. State which dictionary entry they map to and why.
> **Recipient cell type:** Quote the exact word(s) from the sentence (or, if absent, the exact supporting sentence from the same paragraph) that identify the recipient. If no explicit text supports this → REJECT.
> **Signal origin cell type:** Quote the exact word(s) from the sentence (or, if absent, the exact supporting sentence from the same paragraph) that identify the origin cell type. If not mentioned anywhere → write "NA".
> **Compartment localization:** Quote the exact word(s) from the source sentence, a same-paragraph supporting sentence, or a figure legend that localize this rule to a named compartment. State which evidence tier (source_sentence / same_paragraph / figure_or_header / not_stated / explicitly_general) applies and why. Special cases: if the paper explicitly says the rule is compartment-independent → set compartment to "explicitly_general" and quote the phrase. If the paper names a compartment not in the vocabulary → set compartment to "unmapped" and record the verbatim term in raw_compartment_name. If no compartment is stated anywhere → set compartment to "not_specified".
> **Supporting sentences used:** List every sentence (beyond the primary sentence) that was consulted to fill any JSON field, quoted exactly. If all fields are filled from the primary sentence alone, write "none".
> **Decision:** ACCEPT or REJECT — state the reason.

**If any element cannot be supported by a direct quote from the primary sentence or a clearly identified supporting sentence in the same paragraph, do NOT guess or infer broadly.** Instead, REJECT the rule and log the ambiguity to reasoning_log2.txt with a field `"ambiguous": "<description of the ambiguity — which element could not be grounded and why>"` in that DOI's reasoning block — do NOT ask the user. This pipeline runs unattended; there is no interactive user to consult. Only retain rules where every JSON field is traceable to explicit quoted text.

Then for each accepted sentence, record:
- `signal`: the exact named signal (use dictionary terminology where possible)
- `behavior`: the exact named behavior (use dictionary terminology)
- `direction`: "increases", "decreases", or "indeterminate"
- `relationship_type`: "causal", "correlation", or "association"
- `hedge_language`: the exact hedging phrase(s) from the sentence, or "none"
- `recipient_cell_type`: the cell type whose behavior is changed
- `signal_origin_cell_type`: the cell type producing the signal if explicitly stated; otherwise "NA"

## Step 4.5: Ground the paper citation (mandatory — do NOT skip)

**Never generate `paper_citation` from memory.** Author names, journal names, and years must come from a live CrossRef lookup keyed on the DOI you are processing. Even if you "know" the paper, the SKILL requires the grounded value.

For each DOI, once (per paper, not per rule), run:

```bash
curl -s "https://api.crossref.org/works/<DOI>" > /tmp/current_citation.json
```

Then read `/tmp/current_citation.json` and extract, from `message`:
- **first_author_family** = `message.author[0].family`
- **n_authors** = `len(message.author)`
- **journal** = `message["short-container-title"][0]` if present and non-empty, else `message["container-title"][0]`
- **year** = first of `message["published-print"]["date-parts"][0][0]`, `message["published-online"]["date-parts"][0][0]`, `message["issued"]["date-parts"][0][0]` that is non-null

Build `paper_citation` as a single string, exactly one of these two shapes:
- If `n_authors >= 2`: `"<first_author_family> et al., <journal>, <year>"`
- If `n_authors == 1`: `"<first_author_family>, <journal>, <year>"`

Do NOT include initials, do NOT expand "et al." to full author lists, do NOT paraphrase the journal name, do NOT add issue/volume/page. Reuse the same `paper_citation` string on every rule extracted from this DOI.

If the CrossRef call fails, returns HTTP 404, or the required fields are missing:
1. Retry once after a 2-second sleep.
2. If it still fails, set `paper_citation` to the literal string `"CITATION_LOOKUP_FAILED"` and log the DOI + failure reason to reasoning_log2.txt in that DOI's reasoning block with a field `"citation_lookup_error": "<reason>"`. Do NOT invent a citation and do NOT reject rules for this reason alone.

**Print the grounded citation to stdout before the JSON:**

> **Citation grounded — [DOI]:** paper_citation = "<the string built above>" (source: CrossRef, first_author_family=<X>, n_authors=<N>, journal=<J>, year=<Y>)

Delete `/tmp/current_citation.json` after use so no intermediate files persist.

## Step 4.6: Localize the rule to an anatomical compartment (mandatory - do NOT skip)

For each accepted rule, determine whether the paper states an anatomical compartment in which the signal→behavior relationship operates. Apply the following decision procedure in order and stop at the first match:

Tier 1 — Compartment named in the source sentence itself.
If source_sentence contains an anatomical compartment term from the compartment vocabulary (see list below) that grammatically ties the signal→behavior claim to that location (e.g., "in the light zone," "within iBALT structures," "at the subcapsular sinus"), record it.

compartment_evidence_tier = "source_sentence"
compartment_quote = the contiguous verbatim substring of source_sentence that names the compartment

Tier 2 — Compartment named in a supporting sentence in the same paragraph.
If the source sentence does not name a compartment but a sentence in the same paragraph unambiguously localizes the same signal→behavior claim (same signal, same behavior, same cell type) to a named compartment, record it.

compartment_evidence_tier = "same_paragraph"
compartment_quote = the full verbatim supporting sentence (subject to the same quoting rules as source_sentence — no ellipses, no stitching, no paraphrase)
The supporting sentence must also appear in the Supporting sentences used field of the Step 4 reasoning block.

Tier 3 — Compartment named in a figure legend or section header for the same experiment.
Only accept if the figure legend / section header explicitly names the compartment AND explicitly refers to the same signal→behavior claim (e.g., "Figure 3. IL-21-driven B cell proliferation in the light zone"). A generic section header like "Germinal center dynamics" is NOT sufficient — the localization must be tied to the specific rule.

compartment_evidence_tier = "figure_or_header"
compartment_quote = the verbatim figure legend or header text

Tier 4 — Not specified.
If none of the above apply, set compartment to "not_specified". This is the correct default — do NOT guess.

compartment_evidence_tier = "not_stated"
compartment_quote = "NA"

Special case — compartment-independent claims.
If the paper explicitly states the rule operates independently of anatomical location (e.g., "regardless of tissue context," "in all lymphoid organs examined"), set compartment to "explicitly_general" and quote the verbatim phrase in compartment_quote. This is distinct from "not_specified".

Multiple compartments.
If the paper states the same rule operates in more than one named compartment (e.g., "in both the light zone and iBALT"), record compartment as a JSON array of compartment terms, and compartment_quote as an array of the corresponding verbatim substrings, one per compartment.

### Compartment vocabulary

Use the controlled list below (same vocabulary as the compartment-extractor skill, kept in sync intentionally):

subcapsular_sinus, lymph_node_follicle, germinal_center, germinal_center_dark_zone, germinal_center_light_zone, lymph_node_paracortex, lymph_node_medullary_cords, lymph_node, bone_marrow_llpc_niche, bone_marrow_nk_niche, blood, spleen, spleen_white_pulp, mucosa, lung_epithelium, iBALT, not_specified, explicitly_general

Use the same name-mapping table as the compartment-extractor skill (dark zone → germinal_center_dark_zone, etc.). If the paper names a compartment not in the vocabulary, set compartment to "unmapped" and add a field raw_compartment_name with the paper's verbatim wording.
**Parent vs. zone terms:** Use germinal_center_dark_zone or germinal_center_light_zone when the paper specifies a zone. Use germinal_center (parent term) ONLY when the paper names the GC but does not specify DZ or LZ. Do NOT default to the parent term when a zone is named — the more specific tag is always preferred when the paper supports it.

Anti-inference rules for compartments (non-negotiable)
Do NOT infer a compartment from cell type identity. A sentence about centroblasts does not get tagged germinal_center_dark_zone unless the sentence (or a same-paragraph supporting sentence) says so.
Do NOT infer from the paper's overall topic. A paper about germinal centers does not mean every rule is a GC rule — some rules may be cited from lymph node paracortex work, some from bone marrow, some unlocated.
Do NOT infer from methods (e.g., the tissue that was sectioned or the FACS sort gate). The compartment must be stated in the biological claim itself, not in the experimental setup.
When in doubt, use "not_specified". A conservative label is always preferred over an inferred one.

### Signal mapping guide

**Signals do NOT need to appear in the PhysiCell signal dictionary example list.** Any named, specific biological signal from the paper is acceptable — diffusible cytokines, chemokines, surface ligands (e.g., CD40L, FasL, TRAIL), damage signals, etc. Use the exact name from the paper as the `signal` field value. Only reject a signal if it is a generic description (e.g., "antigen stimulation", "activation") rather than a named molecule or contact.

| Mentioned in paper | Maps to signal field |
|---|---|
| Named cytokine or chemokine (IL-6, IL-21, CXCL13, CCL2, CD40L, etc.) | That molecule's name |
| "contact with [cell type]" | contact with Y |
| Damage from attack or drug | damage |
| Mechanical compression | pressure |
| Elapsed time / developmental stage | time |
| Dead cell status | dead / apoptotic / necrotic |
| Unnamed or novel signal | custom:X |

### Behavior mapping guide

| Mentioned in paper | Maps to behavior dictionary term |
|---|---|
| Proliferation, division, cycling | cycle entry (exit from cycle phase 0) |
| Cell death, killing | apoptosis or necrosis |
| Migration, motility, trafficking | migration speed, migration bias in [recipient cell type], chemotactic response to X |
| Differentiation into cell type X | transition to X |
| Phagocytosis, engulfment | phagocytose X |
| Cytotoxic killing | attack X |
| Antibody/cytokine secretion | X secretion |
| Cell fusion | fuse to X |

**Special case — migration bias:** When the behavior maps to "migration bias", the `behavior` field must be written as `"migration bias in [recipient cell type]"` — e.g., `"migration bias in plasmablast"` or `"migration bias in TFH cell"`. This makes each rule self-contained and distinguishes rules where different cell types migrate in response to the same signal.

**Special case — attack / phagocytose without an explicit target:** The templates
`attack X` and `phagocytose X` require that X (the target cell type, pathogen class,
matrix component, etc.) be **explicitly named in the source sentence** — do not infer
the target from surrounding paragraph context. If X is not grounded in the sentence,
write the `behavior` field as bare `"attack"` or `"phagocytose"` and add a top-level
field `"behavior_target_note": "<one-line reason X could not be grounded>"` to the
rule's JSON object — e.g., `"sentence names only 'cytolytic activity' with no target"`.
This makes the omission traceable rather than silently dropping to a non-template value.
Do NOT invent a target; the note is the correct escape hatch when the paper doesn't
name one.

## Step 5: Output format

Return ONLY a JSON array. If no valid mechanistic rules exist, return `[]`.

## Output format (revised)

Each rule object must have these fields:
{
  "source_sentence": "Exact verbatim quote of the primary sentence",
  "source_section": "Free-form string — the exact heading of the section the sentence came from. For research articles this will typically be 'Abstract', 'Introduction', 'Results', or 'Discussion'; for review articles use the paper's own topic-based heading verbatim (e.g., 'Mechanisms of B cell activation', 'Role of IL-21 in germinal centers'). Do NOT force-fit review headings into research-article categories.",

  "relationship_type": "causal / correlation / association",
  "hedge_language": "Exact hedging phrase(s) from the sentence, or 'none'",

  "signal": "Signal name from PhysiCell dictionary",
  "signal_quote": "Contiguous verbatim substring of source_sentence naming the signal — no ellipses",

  "direction": "increases / decreases / indeterminate",
  "direction_quote": "Contiguous verbatim substring of source_sentence containing the directional word(s) (e.g., 'induces', 'suppresses', 'positively correlated') — no ellipses. Write 'none' if no directional word is present.",

  "behavior": "Behavior name from PhysiCell dictionary",
  "behavior_quote": "Contiguous verbatim substring of source_sentence naming the behavior — no ellipses",

  "recipient_cell_type": "Cell type whose behavior is affected",
  "recipient_quote": "Exact verbatim sentence from the paper that identifies this recipient. Must be the source_sentence OR a sentence in the same paragraph.",

  "signal_origin_cell_type": "Cell type producing the signal, or 'NA' if not mentioned",
  "origin_quote": "Exact verbatim sentence from the paper that identifies the origin, or 'NA' if not mentioned",

  "compartment": "Compartment term from vocabulary, 'not_specified', 'explicitly_general', or 'unmapped'. May be a JSON array if the rule is stated to operate in multiple named compartments.",
  "compartment_evidence_tier": "source_sentence | same_paragraph | figure_or_header | not_stated | explicitly_general",
  "compartment_quote": "Contiguous verbatim substring of source_sentence, or the full verbatim supporting sentence / figure legend, or 'NA' if not stated. May be a JSON array parallel to `compartment` when multiple compartments apply.",
  "raw_compartment_name": "OPTIONAL — include this field ONLY when compartment is 'unmapped'. Value is the paper's verbatim wording of the compartment term. Omit this field entirely for all other compartment values.",

  "paper_citation": "Author et al., Journal, Year — MUST be the string built in Step 4.5 from a live CrossRef lookup on the source DOI. Never generate from memory. Use 'CITATION_LOOKUP_FAILED' if the lookup fails after one retry.",
  "source_doi": "DOI of the paper"
}

**Hard rule:** If you cannot fill any `*_quote` field (other than `origin_quote`) with 
a verbatim sentence from the paper, you MUST reject the rule. Do not invent quotes. 
Do not write "implied by context" or "inferred from the paragraph". Either there is an 
explicit textual basis or there is not. Exception: `origin_quote` may be "NA" when the 
signal origin cell type is genuinely absent from the text.

**Hard rule (citation):** `paper_citation` is NEVER free-form. It is copied verbatim from the string built in Step 4.5 (or the literal `"CITATION_LOOKUP_FAILED"`). Writing an author name, journal, or year from memory is a hallucination and is forbidden — even if the DOI is correct. If you catch yourself constructing a citation without having read `/tmp/current_citation.json` for the current DOI in this same DOI's processing block, stop and run Step 4.5.

If one sentence yields multiple distinct rules (e.g., two behaviors or two signals), create a separate object for each rule.

Only accepted rule objects are appended to extracted_rules2.json. Marker records for failed or empty extractions go to a separate file, per prompt_23jul26.txt:

For papers that failed to fetch completely, append this marker to no_rules_extracted2.json (NOT to extracted_rules2.json):
{
  "source_doi": "10.xxxx/...",
  "status": "incomplete_fetch",
  "char_count": 1247,
  "sections_detected": ["abstract"],
  "note": "Only abstract retrieved. Retry via alternative source."
}

For COMPLETE papers where no valid mechanistic rules met the SKILL criteria, append this marker to no_rules_extracted2.json:
{
  "source_doi": "10.xxxx/...",
  "status": "no_rules_found",
  "char_count": <N>,
  "sections_detected": [<list>],
  "note": "Paper fetched completely but no valid mechanistic rules met the SKILL criteria."
}

Keeping the marker records out of extracted_rules2.json ensures that file contains only real rules, while no_rules_extracted2.json tells you which DOIs need re-fetching vs which genuinely had no rules.

## Examples of valid extractions

**Valid — named substrate → named behavior:**
- Sentence: "Oxygen increases cycle entry from 0.00072 towards 0.0072 with a Hill response."
- Signal: oxygen, Direction: increases, Behavior: cycle entry, Recipient: tumor cell

**Valid — contact signal → transition:**
- Sentence: "IL-21 regulates germinal center B cell differentiation and proliferation through a B cell-intrinsic mechanism."
- Signal: IL-21, Direction: increases, Behavior 1: cycle entry (proliferation), Behavior 2: transition to germinal center B cell, Recipient: B cell

**Valid — named chemokine → migration:**
- Sentence: "CXCR5, a chemokine receptor that licenses CD4 T cell access to the B cell zone via responsiveness to CXCL13."
- Signal: CXCL13, Direction: increases, Behavior: chemotactic response to CXCL13 (migration bias), Recipient: CD4 T cell (Tfh)

**Valid — correlation (accepted with flag):**
- Sentence: "The frequency of Tfh cells correlated positively with the frequency of GC B cells."
- relationship_type: "correlation", direction: "increases", hedge_language: "none"
- Note: accepted but flagged as correlation, not causal

**Invalid — signal not in dictionary:**
- Sentence: "Without CD4 T cells, B cell responses are suboptimal."
- Reject: "CD4 T cells" is a cell type, not a named signal in the dictionary

**Invalid — behavior not in dictionary:**
- Sentence: "Antibodies produced when MBCs are reactivated may clear the antigen."
- Reject: "clear antigen" is not a PhysiCell behavior

**Invalid compartment tagging — inference from cell type:**

- Sentence: "IL-21 induces centroblast proliferation."
- Rule accepted with compartment: "not_specified". Do NOT tag as germinal_center_dark_zone even though centroblasts canonically reside there — the sentence does not name the compartment.

**Valid compartment tagging — Tier 1:**

- Sentence: "In the light zone, Tfh-derived IL-21 drives centrocyte selection."
- compartment: "germinal_center_light_zone", compartment_evidence_tier: "source_sentence", compartment_quote: "In the light zone".

**Valid compartment tagging — Tier 2:**

- Source sentence: "IL-21 drives centrocyte proliferation."
- Same-paragraph supporting sentence: "These experiments were performed on light zone B cells sorted from murine germinal centers, and the IL-21 effect was specific to this compartment."
- compartment: "germinal_center_light_zone", compartment_evidence_tier: "same_paragraph", compartment_quote: "<full supporting sentence>".

## Reasoning process

Work through each paper section by section. For research articles follow the order: Abstract (if present) → Introduction → Results → Discussion. For review articles, process all available sections in document order. For every candidate sentence, apply the Step 4 reasoning template above — printed in full so the user can follow along in real time. Then output the final JSON array.

Rules for the reasoning output:
1. Process one paper at a time; print a header (e.g., **Paper 1: DOI …**) before starting each paper.
2. For every candidate sentence write the full Step 4 reasoning block before making an ACCEPT/REJECT decision.
3. After finishing all papers, collect only the ACCEPT decisions into the final JSON array.
4. Include the paper citation and DOI in every JSON object.
5. If you are uncertain about any element, REJECT the rule and log the ambiguity to reasoning_log2.txt (see Step 4). Do NOT stop, and do NOT ask the user — this pipeline runs unattended per prompt_23jul26.txt.
6. After finishing extraction for each paper (and before moving to the next paper), print a one-line compartment tagging summary in this format:

  Compartment tagging summary — [DOI]: N rules total | Tier 1 (source_sentence): X | Tier 2 (same_paragraph): Y | Tier 3 (figure_or_header): Z | not_specified: W | explicitly_general: V | unmapped: U

  This is printed once per paper, immediately after the last rule for that paper has been processed and before the header for the next paper. Its purpose is diagnostic: it lets you spot at a glance whether the extractor is over-inferring compartments (unusually many Tier 1s for papers that don't localize their rules) or under-tagging (all not_specified on a paper that clearly does localize). It has no effect on the JSON output.