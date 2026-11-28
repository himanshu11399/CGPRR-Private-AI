# Evaluation: 40 questions (32 answerable, 8 unanswerable; 16 Roman Hindi/Bengali)
Generator: `template-extractive-stub + sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`  -  run time 0.7 s on CPU

| Metric | Value | Gate | Result |
|---|---|---|---|
| recall@5 | 1.000 | >= 0.90 | PASS |
| MRR | 0.969 | - | - |
| citation_precision | 1.000 | >= 0.95 | PASS |
| numeric_faithfulness_generated | 1.000 | - | - |
| numeric_faithfulness_shown | 1.000 | >= 1.00 | PASS |
| refusal_accuracy | 1.000 | >= 0.90 | PASS |
| false_refusal | 0.000 | <= 0.10 | PASS |
| answer_accuracy | 0.969 | >= 0.85 | PASS |
| blocked_by_guard | 0 | - | - |
| auto_cited_claims | 0 | - | - |

| Slice (answerable) | n | recall@5 | MRR | answer accuracy |
|---|---|---|---|---|
| English | 19 | 1.000 | 0.974 | 0.947 |
| Roman Hindi/Bengali | 13 | 1.000 | 0.962 | 1.000 |

## Retrieval ablation (answerable questions)

| Configuration | recall@5 | English | Roman | MRR | contamination@5 |
|---|---|---|---|---|---|
| hybrid + glossary + filters (shipped) | 1.000 | 1.000 | 1.000 | 0.969 | 0.000 |
|   - no Roman-script glossary | 1.000 | 1.000 | 1.000 | 0.930 | 0.000 |
|   - no metadata filters | 1.000 | 1.000 | 1.000 | 0.798 | 0.781 |
|   BM25 only | 1.000 | 1.000 | 1.000 | 0.964 | 0.000 |
|   dense only | 1.000 | 1.000 | 1.000 | 0.958 | 0.000 |
|   hashing n-grams instead of neural | 1.000 | 1.000 | 1.000 | 0.969 | 0.000 |

## Questions handled wrongly (1)

- **Q19** [en/arithmetic] What is the total cost of MBBS at Aravali for 5 years including hostel?  
  status `answered` ; top-5 ['FEE-HR-ARV-2026', 'SEAT-HR-ARV-2026', 'BOND-HR-2026', 'NEWS-NEETPG-2026', 'CHECKLIST-2026']  
  answer: At Aravali Institute of Medical Sciences, the annual tuition fee for session 2026-27 (management quota) is INR 15,40,000 [FEE-HR-ARV-2026]. The hostel fee including mess is INR 1,95,000 [FEE-HR-ARV-2026]. The refundable caution deposit is INR 60,000 [FEE-HR-ARV-2026]. I can only quote figures exactly as they appear in official notices, so I have not added these up; the total depends on the number of years and any fee revisions. This is for the latest session in our records; tell me if you meant a different year.