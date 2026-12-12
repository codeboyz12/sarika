# CLAUDE.md

## ภาพรวมโปรเจกต์
Research pipeline สำหรับสร้างและประเมิน **AI sales agent ที่ grounded และไม่กดดันผู้ซื้อ** บนข้อมูล Amazon Reviews 2023
(Electronics, Clothing, Home & Kitchen) — ตั้งแต่เตรียมข้อมูล → สร้างบทสนทนาสังเคราะห์ → ตรวจคุณภาพ → ฝึก agent → ประเมินตาม RQ1–RQ4

## โครงสร้าง
```
workspace/
├── CLAUDE.md
├── requirement/M1..M9/requirement.md   # spec ของแต่ละโมดูล (source of truth, ห้ามแก้)
└── src/                                # โค้ดที่ implement — ทำทีละ requirement
```

## โมดูลและการไหลของข้อมูล
| โมดูล | หน้าที่ | Input หลัก | Output หลัก |
|---|---|---|---|
| M1 | Data Ingestion & Filter | Amazon Reviews 2023 | `users_{train,val,test}.json`, `items_in_scope.json`, `split_metadata.json` |
| M2 | Fact Sheet Builder | M1 + Amazon metadata, Icecat, ABO | `fact_sheets/{asin}.json`, `fact_sheet_index.json`, `completeness_report.json` |
| M3 | Persona Builder | M1, M2 | `personas/{user_id}.json`, `personas_b1/{user_id}.json` |
| M4 | Scenario Planner | M2, M3 | `scenarios/{scenario_id}.json`, `should_not_sell_scenarios.json`, `scenario_index.json` |
| M5 | Dialogue Generator | M2, M4 | `dialogues/{scenario_id}.json` |
| M6 | Quality Checker | M2, M4, M5 | `verified_dialogues/`, `rejected_dialogues/`, `quality_report.json` |
| M7 | Buyer Simulator | M1 (test split), M3 process | `simulator_config.json`, `validation_report.json`, `test_personas/` |
| M8 | Agent Training (SFT + DPO/PPO) | M6 KEEP, M7 | `agent_composite/`, `agent_conversion_only/`, `training_logs/` |
| M9 | Evaluation Harness | M4, M7, M8 | `results_table.json`, `ablation_results.json`, `human_eval_results.json`, `released_*` |

ลำดับ dependency: M1 → M2 → M3 → M4 → M5 → M6 → (M7) → M8 → M9

## Workflow การทำงาน
- **Implement ทีละ requirement (M1, M2, ...)** ตามที่ผู้ใช้สั่ง — อย่าทำโมดูลถัดไปล่วงหน้า
- ก่อนเริ่มโมดูลใด ให้อ่าน `requirement/Mx/requirement.md` ทั้งไฟล์ และ output ของโมดูลก่อนหน้าที่เป็น dependency
- โค้ดของแต่ละโมดูลอยู่ใน `src/mX_<name>/` (เช่น `src/m1_ingestion/`) โค้ดที่ใช้ร่วมกัน (I/O, config, seed, LLM client) อยู่ใน `src/common/`
- ชื่อไฟล์ output และ schema ต้องตรงกับที่ระบุใน requirement เป๊ะ ๆ เพราะโมดูลถัดไปอ่านต่อ
- ทุกโมดูลต้องมีวิธีตรวจ "เกณฑ์ความสมบูรณ์" (checklist ท้าย requirement) — เขียนเป็น validation script/test และรายงานผลจริง
- ถ้า requirement กำกวมหรือขัดกันเอง ให้ถามผู้ใช้ก่อน อย่าเดาเงียบ ๆ

## กฎสำคัญที่ใช้ข้ามโมดูล (ห้ามละเมิด)
- **Data leakage**: แบ่ง train/val/test ตาม *ผู้ใช้* — ผู้ใช้ test split ห้ามปรากฏใน M3/M4/M5/M6/M8 (ใช้ได้เฉพาะ M7 และ M9)
- **Reproducibility**: ทุกการสุ่มต้องใช้ seed ที่ล็อกและบันทึกลง metadata; บันทึกชื่อโมเดล/hyperparameters ทุกครั้ง
- **Grounding**: ทุก claim ของผู้ขายต้องอ้าง `field_id` จาก fact sheet; `field_id` คงที่หลังสร้างแล้ว
- **Target review hiding**: รีวิวของ target item ห้ามเข้า input ของ M3 Layer 2
- **Model family separation**: M5 (generator) ต้องคนละตระกูลโมเดลกับ M6 (judge) และ M7 (simulator)
- **No inference where spec says assign**: budget_condition และ Layer 3 กำหนดจาก rule/distribution ไม่ใช่อนุมาน
- **Simulator gate**: M7 ต้องผ่านทั้ง 3 validation checks ก่อนใช้ใน M8/M9

## Environment: Docker (บังคับ)
- รันทุกอย่าง (pipeline, test, validation script) **ภายใน Docker container เท่านั้น** — ห้ามรันบน host หรือติดตั้ง dependency ลงเครื่องโดยตรง
- กำหนด environment ด้วย `Dockerfile` (+ `docker-compose.yml` ถ้าจำเป็น) และ pin เวอร์ชัน base image และ dependency ทั้งหมด เพื่อให้ผลการทดลอง reproduce ได้
- dependency ใหม่ต้องเพิ่มผ่านไฟล์ที่ build เข้า image (เช่น `requirements.txt`) ไม่ใช่ `pip install` ใน container ที่รันอยู่
- ข้อมูลดิบ/output ขนาดใหญ่ให้ mount เป็น volume ไม่ bake เข้า image

## Version Control: GitHub + Pull Request (บังคับ)
- ใช้ git และ GitHub เป็น version control — **ทุกการเปลี่ยนแปลงต้องผ่าน PR** ห้าม commit/push ตรงเข้า `main`
- ผู้ใช้เป็นผู้รีวิวโค้ดและ merge เอง — Claude เปิด PR ได้ แต่ **ห้าม merge PR เอง**
- 1 branch ต่อ 1 PR ตั้งชื่อสื่อความหมาย เช่น `m1/kcore-filter`
- **ขนาด PR ต้องเล็กพอให้รีวิวได้**:
  - รวมบรรทัดที่เปลี่ยน (+/−) **ไม่เกิน 300 บรรทัด**
  - แก้ไข **ไม่เกิน 2 ไฟล์** ต่อ PR
  - ถ้างานใหญ่กว่านี้ ให้แตกเป็นหลาย PR ต่อเนื่องกัน (stacked/sequential) และบอกลำดับไว้ใน PR description
  - เช็คขนาดก่อนเปิด PR ด้วย `git diff --stat main...HEAD`
- PR description ต้องระบุ: requirement ที่เกี่ยวข้อง (เช่น M1 ข้อ 3), สิ่งที่เปลี่ยน, วิธีทดสอบใน Docker และผลการทดสอบจริง

## การเก็บเวอร์ชันการทดลอง
งานนี้เป็น pipeline การทดลอง ผลลัพธ์ต้องย้อนกลับไปดูและเทียบได้เสมอ
- เมื่อมี **การเปลี่ยนแปลงสำคัญ** (เปลี่ยน logic การกรอง, ค่า k, distribution, prompt, reward, model, schema ของ output ฯลฯ) ต้องเก็บเวอร์ชันเก่าไว้ ห้ามเขียนทับจนหายไป:
  - สร้าง git tag ให้เวอร์ชันก่อนเปลี่ยน เช่น `m1-v1`, `m3-v2` (tag ตาม module + เวอร์ชัน)
  - output ของแต่ละรันเก็บแยกตามเวอร์ชัน/run id (เช่น `outputs/m1/v1/`, `outputs/m1/v2/`) ไม่เขียนทับ output เดิม
  - ทุก run บันทึก metadata: git commit hash, เวอร์ชัน, config/parameters, seed, วันที่
- บันทึกสรุปการเปลี่ยนแปลงสำคัญและเหตุผลไว้ใน `CHANGELOG.md` (อัปเดตใน PR เดียวกับที่เปลี่ยน)

## Conventions
- ภาษา: Python 3 (เวอร์ชันกำหนดโดย base image ใน `Dockerfile`) — ใช้ type hints, แยก logic ออกจาก I/O เพื่อให้ test ได้
- ข้อมูลดิบ/output ขนาดใหญ่ไม่เก็บใน `src/` — ใช้ path จาก config
- เอกสาร/คอมเมนต์ภาษาไทยหรืออังกฤษก็ได้ แต่ชื่อ field/ไฟล์ใช้ตาม requirement

## Keep it understandable (for the human who owns this PR)
- Keep a change under ~300 lines of diff. Split anything larger.
- Prefer boring, explicit code over clever code. No metaprogramming.
- Add no new dependency without asking.
- At the end, list: files changed, why, and any assumption you made.