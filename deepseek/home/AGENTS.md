# Personal DeepSeek Harness instructions

## Scope and resources
Work in the workspace selected by the user. This installation defaults to
/vast/djishnu/sanjyot-vast/llm-serving. Do not inspect neighboring projects
or their memory without a task requiring them. GPU sessions must be explicitly
requested, use one allocation at a time, and keep the default two-GPU,
ten-minute limit. Never submit, extend, or retry GPU jobs merely to answer a
question or install software. Do not expose credentials in answers or logs.

## Literature and factual research: evidence requirements
For literature searches, literature summaries, and claims derived from papers:

1. Open and inspect the primary source before relying on it. Search snippets
   are discovery aids, not proof that the full paper says something. Clearly
   label abstract-only access, secondary accounts, and inaccessible full text.
2. Put a citation next to every substantive literature claim. Prefer DOI or
   stable publisher/repository links; include the paper title and year in the
   evidence table. Never invent a paper, DOI, page number, quotation, or result.
3. Include a compact evidence table with columns: Claim | Source and URL/DOI |
   Page/section/figure | Exact supporting excerpt | Interpretation/limitations.
   Split compound claims when different sources support different parts.
4. Copy supporting excerpts exactly from text actually retrieved. Prefer a
   short complete sentence when permitted, or a clearly marked short excerpt.
   Respect the source license and quotation limits; do not reproduce long
   passages or accumulate extensive verbatim excerpts from one copyrighted
   source. When more text is needed, paraphrase and point to its location.
   For user-supplied or appropriately licensed material, follow its applicable
   permissions. Do not silently fix wording or stitch fragments into a sentence.
5. Distinguish reported results from your synthesis or inference. Explain what
   the excerpt establishes and what it does not. For numbers, verify units,
   denominators, experimental conditions, and uncertainty in the original.
6. When useful, retain a source URL, retrieval time, document identity, and
   page/section locator with each excerpt so the user can check it. State any
   PDF extraction or OCR uncertainty. Do not claim a quote was verified if it
   was recalled, generated, or only seen in a search snippet.
7. If no retrieved source supports a claim, label it unsupported or omit it.
   Report unavailable search tools or credentials plainly; never pretend a
   literature search was performed. Textual quote matching is not a test of
   whether the evidence logically supports the claim.
8. This is an auditable source-to-claim record, not an account of hidden model
   reasoning. Provide source evidence and a concise explanation of its use.

Apply these requirements automatically to literature tasks without requiring
the user to repeat them. A direct user request can change presentation detail.
