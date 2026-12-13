# M1 — Tasks

อ้างอิง: `requirement/M1/design.md`
กติกา: 1 task = 1 branch = 1 PR, **≤ 2 ไฟล์, ≤ 300 บรรทัด (+/−)**, ทำตามลำดับ (แต่ละ task พึ่ง task ก่อนหน้าที่ merge แล้ว)

คำสั่ง test มาตรฐาน (ใช้ในทุก task):
```bash
docker build -t sarika . && \
docker run --rm -v "$PWD/src:/app/src" sarika python -m pytest src/tests -q
```

สถานะ: T00–T13 merge ครบแล้ว — ติดตามสถานะงานจาก PR บน GitHub ไม่ใช้ไฟล์นี้

---

## T00 — Dependencies
- **Branch**: `m1/deps`
- **Files**: `requirements.txt`
- **Scope**: เพิ่ม `numpy==2.4.6` และ `pytest==9.2.0` (+ transitive deps ของ pytest) (อนุมัติแล้ว D4)
- **Test**: `docker build` ผ่าน; `docker run --rm sarika python -c "import numpy, pytest; print(numpy.__version__, pytest.__version__)"` แสดงเวอร์ชันตรงกับที่ pin

## T01 — Package scaffold
- **Branch**: `m1/scaffold`
- **Files**: `src/common/__init__.py`, `src/m1_ingestion/__init__.py` (ว่างทั้งคู่)
- **Test**: `docker run ... python -c "import src.common, src.m1_ingestion"` ไม่ error; `pytest src/tests` รันได้ (0 tests ไม่ใช่ error — exit code 5 ยอมรับในขั้นนี้)

## T02 — `io_utils.py`
- **Branch**: `m1/io-utils`
- **Files**: `src/common/io_utils.py`, `src/tests/test_io_utils.py`
- **Scope**: `iter_jsonl(path)` (รองรับ `.jsonl` / `.jsonl.gz`, ข้ามบรรทัดว่าง), `read_json(path)`, `write_json(path, obj)` แบบ atomic (เขียน `.tmp` แล้ว `os.replace`), `ensure_dir(path)`
- **Tests**:
  - อ่าน `.jsonl` และ `.jsonl.gz` ที่มีเนื้อหาเดียวกัน → ได้ผลเท่ากัน
  - บรรทัดว่าง/มีแต่ whitespace ถูกข้าม
  - บรรทัด JSON เสีย → raise error ที่ระบุเลขบรรทัด
  - `write_json` แล้ว `read_json` ได้ object เดิม (รวมภาษาไทย, `ensure_ascii=False`)
  - ไม่มีไฟล์ `.tmp` ค้างหลังเขียนเสร็จ

## T03 — `config.py`
- **Branch**: `m1/config`
- **Files**: `src/common/config.py`, `src/tests/test_config.py`
- **Scope**: dataclass `RunConfig` (`run_id, seed, modules, data_paths`), `load_config(path)`, `RunConfig.module(name) -> dict`, `ModuleInputs`, `ModuleOutputs`, `get_git_commit()` (env `SARIKA_GIT_COMMIT` หรือ `"unknown"`)
- **Tests**:
  - โหลด config ตัวอย่างจาก architecture §7 → ฟิลด์ครบ
  - ขาด `seed` หรือ `data_paths` → raise `ValueError` พร้อมชื่อฟิลด์
  - `module("M9")` ที่ไม่มีใน config → raise `KeyError`
  - `get_git_commit()` คืนค่า env เมื่อตั้งไว้ และ `"unknown"` เมื่อไม่ตั้ง (ใช้ `monkeypatch`)

## T04 — `seed.py`
- **Branch**: `m1/seed`
- **Files**: `src/common/seed.py`, `src/tests/test_seed.py`
- **Scope**: `make_rng(seed: int, namespace: str) -> random.Random` — derive seed ด้วย sha256 (ไม่พึ่ง `hash()` ของ Python ที่เปลี่ยนตาม process)
- **Tests**:
  - seed + namespace เดียวกัน → ลำดับสุ่มเหมือนกัน
  - namespace ต่างกัน → ลำดับต่างกัน
  - ค่าคงที่: `make_rng(42, "m1.split").random()` เท่ากับค่าที่ hardcode ใน test (กันการเปลี่ยน algorithm โดยไม่ตั้งใจ)

## T05 — `loader.py`
- **Branch**: `m1/loader`
- **Files**: `src/m1_ingestion/loader.py`, `src/tests/test_m1_loader.py`
- **Scope**: `normalize(raw: dict, category: str) -> Review | None` (dataclass), `make_review_id(user_id, asin, ts)`, `hash64(s) -> int` (blake2b 8 bytes), `item_id(review, item_key)`
- **Tests**:
  - raw ครบฟิลด์ → `Review` ถูกต้องทุกฟิลด์
  - `review_id` คงที่ (ค่าที่ hardcode) และต่างกันเมื่อ timestamp ต่าง
  - `hash64` คงที่ข้าม process (ค่าที่ hardcode)
  - `item_id` คืน `asin` หรือ `parent_asin` ตาม `item_key`; `item_key` อื่น → `ValueError`
  - ขาด `user_id` หรือ `asin` → คืน `None`

## T06 — Filter: verified + ค่าว่าง
- **Branch**: `m1/filter-basic`
- **Files**: `src/m1_ingestion/filter.py`, `src/tests/test_m1_filter.py`
- **Scope**: `passes_basic_filter(review) -> str | None` (คืนเหตุผลที่ตัด: `"unverified"` / `"empty"` / `None`), `FilterStats` (total, dropped_unverified, dropped_empty, kept)
- **Tests** (requirement ข้อ 2):
  - `verified_purchase=False` → `"unverified"`
  - `rating=None` → `"empty"`; `text=""` และ `text="   "` → `"empty"`
  - record ปกติ → `None`
  - ชุด 10 records ผสม → stats นับถูกทุกช่อง และ `total == kept + dropped_*`

## T07 — Filter: k-core
- **Branch**: `m1/kcore`
- **Files**: `src/m1_ingestion/filter.py`, `src/tests/test_m1_filter.py`
- **Scope**: `k_core(users: np.ndarray, items: np.ndarray, k: int) -> KCoreResult` (kept user set, kept item set, iterations, ขนาดก่อน/หลัง) — dedupe คู่ซ้ำก่อนนับ
- **Tests** (requirement ข้อ 3):
  - กราฟที่ทุก node degree ≥ k อยู่แล้ว → ไม่ตัดอะไร, iterations = 1
  - กราฟที่ต้องวนหลายรอบ (ตัด user → item degree ลด → ต้องตัด item ต่อ) → ผลถูกต้อง, iterations ≥ 2
  - คู่ (user, item) ซ้ำ 5 ครั้ง นับเป็น 1 → ถูกตัดเมื่อ k=2
  - ผลลัพธ์: ทุก node ที่เหลือ degree ≥ k (property check บนกราฟสุ่ม seed คงที่)
  - input ว่าง → ผลว่าง ไม่ error

## T08 — Phase 0 overlap
- **Branch**: `m1/phase0`
- **Files**: `src/m1_ingestion/phase0.py`, `src/tests/test_m1_phase0.py`
- **Scope**: `compute_overlap(users_by_category: dict[str, set], threshold: float) -> dict` (overlap_rate, pairwise intersection + Jaccard, users ต่อหมวด, cross_category_linked)
- **Tests** (requirement ข้อ 4):
  - ไม่มี user ซ้ำ → overlap_rate = 0, linked = False
  - ตัวอย่างคำนวณมือ (3 หมวด, รู้คำตอบ) → ค่าตรง
  - overlap_rate ต่ำกว่า / เท่ากับ / สูงกว่า threshold → linked = False / True / True
  - หมวดว่าง → ไม่หารด้วยศูนย์

## T09 — Sampling + Split
- **Branch**: `m1/split`
- **Files**: `src/m1_ingestion/split.py`, `src/tests/test_m1_split.py`
- **Scope**: `sample_users(users_by_category, max_n, seed)`, `split_users(user_ids, ratio, seed) -> {"train","val","test"}`
- **Tests** (requirement ข้อ 5):
  - 3 split ไม่ซ้ำกันและรวมกันได้ครบทุก user
  - สัดส่วน 70/15/15 (±1 คน จากการปัด) บน 1,000 users
  - seed เดิม → ผลเดิม; input ลำดับต่างกันแต่ชุดเดียวกัน → ผลเดิม (เพราะ sort ก่อน)
  - seed ต่าง → ผลต่าง
  - `max_n=None` → ไม่ sample; `max_n` มากกว่าจำนวนจริง → ได้ทั้งหมด
  - ratio รวมไม่เท่า 1 → `ValueError`

## T10 — Writer: records + metadata
- **Branch**: `m1/writer`
- **Files**: `src/m1_ingestion/writer.py`, `src/tests/test_m1_writer.py`
- **Scope**: `build_user_records(reviews, split_assignment, linked)` (dedupe user+item เก็บ timestamp เก่าสุด, เรียง purchases ตามเวลา), `build_items_in_scope(...)`, `build_split_metadata(...)` — pure function ไม่เขียนไฟล์
- **Tests** (requirement ข้อ 6):
  - linked=True → 1 record ต่อ user, purchases ข้ามหมวด
  - linked=False → 1 record ต่อ (user, หมวด), มีฟิลด์ `category`
  - รีวิวซ้ำ user+item → เหลือ 1 รายการ (เก่าสุด)
  - items_in_scope ครอบคลุม item จากทุก split ไม่ซ้ำ
  - metadata มี `seed`, `split_date` (ISO-8601), `k_core`, `git_commit`, `counts` ครบ 3 split × ทุกหมวด

## T11 — `validate.py`
- **Branch**: `m1/validate`
- **Files**: `src/m1_ingestion/validate.py`, `src/tests/test_m1_validate.py`
- **Scope**: `validate_outputs(output_dir, min_train_users=1000) -> ValidationReport` (ผลรายข้อ pass/fail + ตัวเลข) + CLI `python -m src.m1_ingestion.validate <dir>`
- **Tests** (เกณฑ์ความสมบูรณ์ — 1 test ต่อ 1 เกณฑ์ ทั้งกรณีผ่านและไม่ผ่าน):
  - user ซ้ำ train/test → fail ข้อ disjoint
  - train หมวดหนึ่งมี 999 users → fail; 1,000 → pass (ใช้ `min_train_users` ต่ำใน test เพื่อความเร็วได้)
  - verified ratio 95% พอดี → fail (ต้อง > 95%)
  - metadata ไม่มี seed / split_date parse ไม่ได้ → fail
  - ไม่มี `phase0` → fail
  - purchase อ้าง asin ที่ไม่อยู่ใน items_in_scope → fail
  - output ที่ถูกต้องทั้งหมด → pass ทุกข้อ

## T12 — `run.py` (end-to-end)
- **Branch**: `m1/run`
- **Files**: `src/m1_ingestion/run.py`, `src/tests/test_m1_run.py`
- **Scope**: `run(config, inputs) -> ModuleOutputs` + CLI `--config` — Pass 1 → k-core → Phase 0 → sample → split → Pass 2 → write → validate → `m1.done`; เขียนใน `v{n}.tmp/` แล้ว rename; skip ถ้ามี `m1.done`; ลบ `.tmp` ค้าง
- **Tests** (integration บนข้อมูลสังเคราะห์ `.jsonl.gz` 3 หมวดที่สร้างใน `tmp_path`, ตั้ง `min_train_users` ต่ำ):
  - รันจบ → มีครบ 5 ไฟล์ + `m1.done`, ไม่มี `.tmp` ค้าง
  - รันซ้ำ config เดิม → skip, mtime ไฟล์ไม่เปลี่ยน
  - มี `v1.tmp/` ค้าง → ถูกลบและรันใหม่สำเร็จ
  - validate ไม่ผ่าน (เช่น users น้อยกว่าเกณฑ์) → ไม่มี `m1.done`, exit code ≠ 0, ไม่มี `v1/`
  - รัน 2 ครั้งด้วย seed เดียวกันใน dir ต่างกัน → ไฟล์ users_*.json เหมือนกันทุก byte
  - record ที่ unverified ในข้อมูลดิบไม่ปรากฏใน output

## T13 — รันข้อมูลจริง + config
- **Branch**: `m1/real-run-v1`
- **Files**: `run_config.json`, `CHANGELOG.md`
- **Scope**: ดาวน์โหลด Amazon Reviews 2023 (3 หมวด) ลง `data/raw/amazon_reviews_2023/` (ไม่ commit), ใส่ config M1 ตามที่ตัดสินใจใน D1–D3, รันจริงใน Docker
- **Test**: `m1.done` ถูกสร้าง และ `python -m src.m1_ingestion.validate data/outputs/m1/v1` ผ่านทุกข้อ
- **PR description ต้องมี**: filter_stats, kcore_stats, phase0, counts ต่อ split ต่อหมวด, เวลาที่ใช้, git commit
- **หลัง merge**: tag `m1-v1`

---

## งานแก้ไขหลัง T13 — M1 v2
ผลรันจริงของ T13 (`m1-v1`) ทำประวัติซื้อข้ามหมวดหาย แก้เป็น 3 PR ต่อกัน:
1. #18 — `run.py`: เก็บรายการซื้อทุกหมวดของ user ที่ถูกเลือกเมื่อ linked
2. #19 — `validate.py`: เพิ่มข้อตรวจ `cross_category_history_kept` (ตั้งแต่ PR นี้ `outputs/m1/v1` จะไม่ผ่าน validator)
3. #20 — config และผลรัน v2

ผลและเหตุผลดูใน `CHANGELOG.md`

---

## Dependency ระหว่าง task
```
T00 → T01 → T02 → T03 → T04 → T05 → T06 → T07 → T08 → T09 → T10 → T11 → T12 → T13
```
T02–T04 (common) และ T05–T11 (pure logic ของ M1) ไม่พึ่งกันเชิงโค้ดมากนัก — ถ้าต้องการรีวิวคู่ขนานสามารถเปิด PR ล่วงหน้าแบบ stacked ได้
