# Recall at 5 on 24 questions of our own

Baseline (plain BM25, all chunks): **19/24 = 79%**. Ours (filtered, boosted, de-duplicated, links followed): **21/24 = 88%**. Ours with the query rewrite: **21/24 = 88%**.

| ID | Question | Baseline | Ours | Ours + rewrite | Top result with rewrite |
|---|---|---|---|---|---|
| R01 | A policy starts on 20 December 2026. How many hours does the customer  | no | no | no | 16_Motor_Claims_Manual_2026.pdf, section 1.16 |
| R02 | Is the labour for painting a panel depreciated? | yes | yes | yes | 15_Policy_Wording_Private_Car_v5.pdf, clause C3 |
| R03 | What happens to the customer's bonus at renewal if we pay an own-damag | yes | yes | yes | 15_Policy_Wording_Private_Car_v5.pdf, clause G1 |
| R04 | Does the zero dep cover pay the full cost of a new battery? | no | no | no | 05_Surveyor_Guidelines.pdf, clause S1 |
| R05 | Which material group is a fog lamp recorded under? | yes | yes | yes | 05_Surveyor_Guidelines.pdf, clause S1 |
| R06 | Once the last document arrives, how long does LaneSure take to settle  | yes | yes | yes | 15_Policy_Wording_Private_Car_v5.pdf, clause F5 |
| R07 | What papers does the customer need to send for a flood claim where wat | yes | yes | yes | 05_Surveyor_Guidelines.pdf, clause S3 |
| R08 | Can a claims executive reject a claim because it was reported late? | yes | yes | yes | 04_Claims_Desk_SOP.docx, section 3 |
| R09 | Who is allowed to see a policyholder's full mobile number? | yes | yes | yes | 04_Claims_Desk_SOP.docx, section 2 |
| R10 | The driver only had a learner's licence. Is the licence valid for the  | yes | yes | yes | 16_Motor_Claims_Manual_2026.pdf, section 3.5 |
| R11 | How quickly must a survey be assigned for a claim in Chennai? | no | yes | yes | Circular_LS-CL-2026-08.pdf, paragraph 1 |
| R12 | What must we collect from the payee before paying out more than one la | yes | yes | yes | Circular_LS-CL-2025-04.pdf, paragraph 1 |
| R13 | An accident happened in Thane and the car was towed. What is the towin | yes | yes | yes | 16_Motor_Claims_Manual_2026.pdf, section 7.3 |
| R14 | Within how many working days must a complaint be acknowledged? | yes | yes | yes | 14_Grievance_Redressal_Policy.pdf, clause R2 |
| R15 | The customer kept cranking the engine while the car stood in water. Do | yes | yes | yes | 15_Policy_Wording_Private_Car_v5.pdf, clause E4 |
| R16 | When is a repair treated as a write-off instead of being repaired? | no | no | no | 13_Helpline_Call_Transcripts.md, Caller: |
| R17 | After how many claim-free years does the bonus reach 50 percent? | yes | yes | yes | 15_Policy_Wording_Private_Car_v5.pdf, Schedule C |
| R18 | Can the customer sign the discharge voucher on the app instead of on p | yes | yes | yes | Circular_LS-CL-2026-05.pdf, paragraph 1 |
| R19 | What are the helpline's opening hours? | no | yes | yes | 16_Motor_Claims_Manual_2026.pdf, Situation D |
| R20 | A Pune executive read a Delhi NCR memo raising approval limits. Does i | yes | yes | yes | Memo_NR-2_2026-14_Delhi_NCR.pdf, paragraph 1 |
| R21 | A document on the claim file is blank and cannot be read. What should  | yes | yes | yes | 16_Motor_Claims_Manual_2026.pdf, section 2.8 |
| R22 | Must one of the photographs for a photo assessment show the odometer? | yes | yes | yes | Circular_LS-CL-2025-22.pdf, paragraph 2 |
| R23 | What compulsory deductible applies to an 1,800 cc car on a policy that | yes | yes | yes | 15_Policy_Wording_Private_Car_v5.pdf, Schedule B |
| R24 | Consumables add-on mein engine oil ka paisa milega kya? | yes | yes | yes | 08_Customer_FAQ.md, Are engine oil and nuts and bolts covered? |
