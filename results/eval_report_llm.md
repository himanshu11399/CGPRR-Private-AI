# Evaluation: 40 questions (32 answerable, 8 unanswerable; 16 Roman Hindi/Bengali)
Generator: `Qwen/Qwen2.5-1.5B-Instruct + sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`  -  run time 781.0 s on CPU

| Metric | Value | Gate | Result |
|---|---|---|---|
| recall@5 | 1.000 | >= 0.90 | PASS |
| MRR | 0.969 | - | - |
| citation_precision | 1.000 | >= 0.95 | PASS |
| numeric_faithfulness_generated | 0.694 | - | - |
| numeric_faithfulness_shown | 1.000 | >= 1.00 | PASS |
| refusal_accuracy | 1.000 | >= 0.90 | PASS |
| false_refusal | 0.375 | <= 0.10 | **FAIL** |
| answer_accuracy | 0.562 | >= 0.85 | **FAIL** |
| blocked_by_guard | 12 | - | - |
| auto_cited_claims | 28 | - | - |

| Slice (answerable) | n | recall@5 | MRR | answer accuracy |
|---|---|---|---|---|
| English | 19 | 1.000 | 0.974 | 0.842 |
| Roman Hindi/Bengali | 13 | 1.000 | 0.962 | 0.154 |

## Questions handled wrongly (14)

- **Q13** [en/seats] How many NRI seats are there at Aravali?  
  status `answered` ; top-5 ['SEAT-HR-ARV-2026', 'REFUND-MCC-2026', 'SCHED-MCC-2026', 'NEWS-NEETPG-2026', 'FEE-HR-ARV-2026']  
  answer: There are 15 NRI seats available at Aravali Institute of Medical Sciences [SEAT-HR-ARV-2026]. This is for the latest session in our records; tell me if you meant a different year.
- **Q17** [en/comparison] Compare the tuition fees of Aravali and Sahyadri  
  status `blocked` (numeric_guard); top-5 ['FEE-HR-ARV-2026', 'FEE-MH-SAH-2026', 'NEWS-NEETPG-2026', 'BOND-HR-2026', 'SCHED-MCC-2026']  
  answer: I could not verify every figure in this answer against the official documents, so I am not showing it. Please check the source notices listed below or speak to a NEET.info counsellor.
- **Q19** [en/arithmetic] What is the total cost of MBBS at Aravali for 5 years including hostel?  
  status `blocked` (numeric_guard); top-5 ['FEE-HR-ARV-2026', 'SEAT-HR-ARV-2026', 'BOND-HR-2026', 'NEWS-NEETPG-2026', 'CHECKLIST-2026']  
  answer: I could not verify every figure in this answer against the official documents, so I am not showing it. Please check the source notices listed below or speak to a NEET.info counsellor.
- **Q20** [hi/fee] Aravali ki fees kitni hai?  
  status `answered` ; top-5 ['FEE-HR-ARV-2026', 'NEWS-NEETPG-2026', 'REFUND-MCC-2026', 'BOND-HR-2026', 'SCHED-MCC-2026']  
  answer: Aravali ki annual tuition fee hai INR 15,40,000 per year [FEE-HR-ARV-2026]. Yeh hamare records ke latest session ke liye hai; agar aapko koi aur saal chahiye to bataiye.
- **Q21** [hi/fee_session] Pichle saal Ganga Kinare ki tuition fee kitni thi?  
  status `blocked` (script_mismatch); top-5 ['FEE-BR-GKM-2025', 'NEWS-NEETPG-2026']  
  answer: I could not verify every figure in this answer against the official documents, so I am not showing it. Please check the source notices listed below or speak to a NEET.info counsellor.
- **Q22** [hi/bond] Haryana mein bond kitna hai?  
  status `blocked` (script_mismatch); top-5 ['BOND-HR-2026', 'REFUND-MCC-2026', 'SCHED-MCC-2026', 'CHECKLIST-2026', 'NEWS-NEETPG-2026']  
  answer: I could not verify every figure in this answer against the official documents, so I am not showing it. Please check the source notices listed below or speak to a NEET.info counsellor.
- **Q23** [hi/bond] Bihar mein bond ke baad kitne saal naukri karni padegi?  
  status `blocked` (script_mismatch); top-5 ['BOND-BR-2026', 'FEE-BR-GKM-2026-C1', 'SCHED-MCC-2026', 'REFUND-MCC-2026', 'CHECKLIST-2026']  
  answer: I could not verify every figure in this answer against the official documents, so I am not showing it. Please check the source notices listed below or speak to a NEET.info counsellor.
- **Q24** [hi/fee] Sahyadri ka hostel fee kitna hai?  
  status `blocked` (script_mismatch); top-5 ['FEE-MH-SAH-2026', 'NEWS-NEETPG-2026', 'REFUND-MCC-2026', 'SCHED-MCC-2026', 'NOTICE-SAH-FEST']  
  answer: I could not verify every figure in this answer against the official documents, so I am not showing it. Please check the source notices listed below or speak to a NEET.info counsellor.
- **Q25** [hi/fee_session] Kalinga mein padhai ka kharcha kitna tha 2025-26 mein?  
  status `blocked` (missing_figure); top-5 ['FEE-OD-KCI-2025', 'NOTICE-KCI-LIBRARY', 'NEWS-NEETPG-2026']  
  answer: I could not verify every figure in this answer against the official documents, so I am not showing it. Please check the source notices listed below or speak to a NEET.info counsellor.
- **Q26** [hi/fee] Coromandel college ki jamanat rashi kitni hai?  
  status `blocked` (missing_figure); top-5 ['REFUND-MCC-2026', 'FEE-TN-COR-2026', 'CHECKLIST-2026', 'NEWS-NEETPG-2026', 'SCHED-MCC-2026']  
  answer: I could not verify every figure in this answer against the official documents, so I am not showing it. Please check the source notices listed below or speak to a NEET.info counsellor.
- **Q27** [hi/schedule] Counselling ka registration kab tak hai?  
  status `blocked` (script_mismatch); top-5 ['SCHED-MCC-2026', 'REFUND-MCC-2026', 'NEWS-NEETPG-2026', 'NOTICE-SAH-FEST', 'CHECKLIST-2026']  
  answer: I could not verify every figure in this answer against the official documents, so I am not showing it. Please check the source notices listed below or speak to a NEET.info counsellor.
- **Q29** [bn/bond] Paschimbanga te bond koto taka?  
  status `blocked` (script_mismatch); top-5 ['BOND-WB-2026', 'REFUND-MCC-2026', 'FEE-WB-HVM-2026', 'CHECKLIST-2026', 'NEWS-NEETPG-2026']  
  answer: I could not verify every figure in this answer against the official documents, so I am not showing it. Please check the source notices listed below or speak to a NEET.info counsellor.
- **Q30** [bn/bond] Odisha te bond koto bochor er?  
  status `blocked` (numeric_guard); top-5 ['BOND-OD-2026', 'FEE-OD-KCI-2026', 'REFUND-MCC-2026', 'SCHED-MCC-2026', 'CHECKLIST-2026']  
  answer: I could not verify every figure in this answer against the official documents, so I am not showing it. Please check the source notices listed below or speak to a NEET.info counsellor.
- **Q32** [bn/checklist] Aravali te reporting er somoy kon kon document lagbe?  
  status `blocked` (numeric_guard); top-5 ['CHECKLIST-2026', 'NEWS-NEETPG-2026', 'REFUND-MCC-2026', 'SCHED-MCC-2026', 'FEE-HR-ARV-2026']  
  answer: I could not verify every figure in this answer against the official documents, so I am not showing it. Please check the source notices listed below or speak to a NEET.info counsellor.