# Ask-IIITDM V2 · Six personal questions

29 December 2026 · Developer-led review of the local student beta. Keep these examples for regression testing. The questions differ from the original 30. The user reported an overall improvement but supplied no individual correctness ratings in this PDF. The judgments below are the reviewer's.

## What changed

The original Q13 answered the CGPA part but drifted into semester overload limits and an isolated number. The new NPTEL response identifies the relevant number in one sentence. Original Q22 found the March event dates when the student supplied the names. The new broad and even-semester queries missed the event. This is sensitivity to wording. Q8 previously pasted a programme list, while the new answer presents different totals without resolving which applies. Original Q30 asked about Vandalur late at night, a different journey from the new airport query. Neither answer provided a usable route.

## What a student needed

1. **Airport to campus — misleading.** The [2024 handbook, p. 3](../../data/raw_pdfs/freshers-handbook-2024.pdf#page=3) shows a walk to Trisulam railway station, train to Tambaram, walk to Tambaram bus terminus, bus toward Kandigai via Perungalathur and Vandalur Zoo, then an auto for about 2 km. The Egmore label belongs to the Park–Tambaram line. The student does not go back through Egmore from Trisulam. Treat this as the historical map, with no guarantee of current service frequency. S1 in replay contained disordered diagram labels. The page was found but the connections were lost.

2. **Degree credits — relevant facts, unresolved question.** Ask for programme, branch and curriculum year before giving a personal total. The [2025 FAQ, p. 2](../../data/raw_pdfs/faq-2025.pdf#page=2) lists a 157-credit B.Tech minimum. Page 19 of the [B.Tech](../../data/raw_pdfs/btech-ordinance.pdf#page=19) and [Dual Degree](../../data/raw_pdfs/dd-ordinance.pdf#page=19) ordinances describes approximate design totals of 175 and 210. They are different types of claim. For example, Smart Manufacturing totals differ between [2020, p. 4](../../data/raw_pdfs/bt-sm-2020.pdf#page=4) and [2025, p. 4](../../data/raw_pdfs/bt-sm-2025.pdf#page=4). Replay retrieved both ordinances and the FAQ, with no branch curriculum.

3. **All fests — partial and overinclusive.** [Aug–Dec 2026, p. 1](../../data/raw_pdfs/calendar-jul-nov-2026-new.pdf#page=1) lists Freshers' Sports Fest, Meraki and Virasat. A calendar entry alone does not establish that a campaign or observance is a student fest. The reply only used odd-semester evidence. Offer named events by term and explain that the sources do not establish an exhaustive list.

4. **Even-semester fests — missed available evidence.** The [Jan–May 2026 calendar, p. 1](../../data/raw_pdfs/calendar-jan-may-2026.pdf#page=1) lists Samgatha × Vashisht on March 27–31 and E-Summit on January 31 and February 1. Describe E-Summit as a listed event. These dates cannot establish the next year's schedule. In replay one of seven passages was from this calendar, but neither named event entered the candidate pool. The refusal was understandable given the context, yet the system failed the student's question.

5. **On-duty timing — correct for the question asked.** Application before the on-duty period starts is supported. Add that prior approval is required. The [Jan–May circular, p. 4](../../data/raw_pdfs/attendance-jan-may-2026.pdf#page=4) and [Jul–Nov circular, p. 1](../../data/raw_pdfs/attendance-jul-nov-2026.pdf#page=1) also give procedural information. No fixed lead time in days should be inferred.

6. **NPTEL credits — right number, overbroad wording.** The [FAQ, pp. 3–4](../../data/raw_pdfs/faq-2025.pdf#page=3) gives a nine-credit B.Tech/DD transfer cap. More courses can be completed. Extra credits do not replace required in-house elective credits. Both the cap and exception reached the model in replay. This is a wording and qualification failure.

## Recommendation

Keep GPT-OSS 20B and the current pipeline fixed. Start with an offline check of calendar coverage for broad event questions, including synonyms and the even/odd semester distinction. Retrieve the calendar rows for the applicable term or terms before ranking individual events. Check that a source actually classifies an item as a fest. Add a reviewed text description of the route map alongside page 3. For rules, distinguish the programme, edition, type of limit and exceptions. Check both a version-specific question and an underspecified one. Keep unknown future dates and live transport frequency as negative tests.

No changes to application behavior or model calls were made for this review. The PDF's S-labels are localhost anchors, so the original evidence payloads cannot be recovered from the export. A separate V2 process replayed each question with generation blocked. Its passage selections are diagnostic evidence, not a log of the original six requests. Retain document name, physical page and quoted passage in future feedback exports.
