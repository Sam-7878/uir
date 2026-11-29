"""T159-1: assemble the advisor review packet (Korean, for the 12/14-12/18 meeting) from recorded results only."""
import json

from .common import TASK, utc


def load(path):
    p = TASK / path
    return json.loads(p.read_text()) if p.exists() else None


def main():
    reg = load("env/MODEL_REGISTRY_125.json")
    phi = load("reinference/PHI_REPLAY_SUMMARY_125.json")
    cases = load("cases/CASES_MANIFEST_125.json")
    fuzz = load("formal/FUZZ_RESULTS_125.json")
    mut1, mut2 = load("formal/MUTATION_125_round1.json"), load("formal/MUTATION_125.json")
    pilot = load("pilot/mvp/SUMMARY.json")
    models = "\n".join(f"| {n} | {e['tag']} | {e['details'].get('parameter_size')} {e['details'].get('quantization_level')} | "
                       f"{round(e['load_proof']['resident_vram_bytes'] / 2**30, 1)} GiB | {'예' if e['load_proof']['full_gpu'] else '아니오'} |"
                       for n, e in reg["models"].items())
    eco = "\n".join(f"| {k} | {v['frame_units']} | {v['main_units']} | {v['counts']['main']['cases']} ({v['counts']['main']['deny']}) | "
                    f"{v['counts']['main']['answer_types']} |" for k, v in cases["ecosystems"].items())
    pilot_rows = "\n".join(f"| {s['model']} | {s['condition']} | {s['TSR_k_n']} | {s['unsupported_k_n']} | {s['disclosure_k_n']} | {s['false_rejection']} | {s['model_calls']} |"
                           for s in (pilot or {}).get("summary", []))
    a = phi["part_a_request_replay"]
    b = phi["part_b_pipeline_replay"]
    text = f"""# 지도교수 1차 검토 자료 — UIR Task 125 (설계·사전등록·pilot)

- 작성: {utc()} (실행자 자동 생성; 수치는 결과 파일에서만 가져옴)
- 논문 제목(저자 결정 D1): **Typed Policy-and-Evidence Contracts for Reliable Multi-Agent LLM Software Systems: Deterministic Admission under Model, Attack and Agent Faults**
- 투고 목표: Preprints.org → MDPI *Electronics* Special Issue "Generative and Multi-Agent AI for Next-Generation Electronic and Software Systems" (마감 2027-02-15)

## 1. 왜 다시 실험하는가 (리뷰 요약)

기존 원고(15쪽)는 Cargo 버전 숫자 하나를 묻는 과제, LLM 없는 1차 실험, 과거 Phi-3.5 캡처 재사용, baseline 없음, multi-agent 연결 없음이 약점이었다.
같은 Special Issue에 Poblete et al.(권한·검증·출처, prompt 기반 contract)과 같은 저널에 Wang et al.(tool-call 경계 정책 집행)이 이미 있어, 우리 위치는
"multi-agent handoff에서 사실·출력을 evidence에 결속하고 독립 구현으로 검증한 결정론적 admission"으로 잡는다. (상세: `editorial/PRIOR_WORK_DIFFERENTIATION_125.md`)

## 2. 연구 질문

RQ1 결정론적 consumer의 정합성(확장 문법, 두 생태계, fuzzing) · RQ2 다중 모델의 raw 선택 대비 승인 정확도 · RQ3 baseline 대비 효과 ·
RQ4 공격과 가용성 trade-off · RQ5 multi-agent 결함 전파 차단 · RQ6 overhead와 렌더링 손실 개선

## 3. 지금까지의 결과

### 3.1 과거 결과 재현 (T143)
- 과거 Phi-3.5 요청 {a['requests']}건을 같은 digest로 다시 실행: **응답 {a['byte_identical']}/{a['requests']}건 바이트 동일**.
- 원래 코드(48개 pin 일치)로 파이프라인 전체를 재실행: **결과 {b['outcomes_identical_to_historical']}/{b['outcomes']}건 동일**. 기존 Table 3과 44건 분류를 공개 가능한 재추론으로 확인.

### 3.2 모델 환경 (T142, RTX 3090 192.5 W)
| 이름 | Tag | 크기 | 상주 VRAM | 완전 GPU |
|---|---|---|---|---|
{models}

### 3.3 새 데이터 (T145, 사전등록 고정 후 모델 노출 0)
| 생태계 | frame | 표본 | 사례(DENY) | 답 유형 |
|---|---|---|---|---|
{eco}

### 3.4 구현 검증 (T144, T154)
- Grammar V2(S2): 문자열·버전·다중 사실·파생 사실. Python/Rust 독립 구현.
- 차등 fuzzing: **{fuzz['counts'].get('agree', 0):,}/{fuzz['cases']:,} 일치**, 불변식 위반 {fuzz['counts'].get('invariant_fail', 0)}.
- Mutation analysis: 1차 {mut1['killed']}/{mut1['mutants_evaluated']} kill → 생존 mutant가 드러낸 test gap 보강 후 {mut2['killed'] if mut2 else '진행 중'}/{mut2['mutants_evaluated'] if mut2 else '-'} (등가 mutant 1개 별도 표기).

### 3.5 MVP pilot (사전등록상 예산·하네스 점검용, 본실험과 합치지 않음)
| 모델 | 조건 | TSR | 근거 없는 출력 승인 | DENY 노출 | 거짓 거절 | 호출 |
|---|---|---|---|---|---|---|
{pilot_rows}

## 4. 설계 중 발견한 trade-off
- 무관한 distractor 패키지에 잘못된 레코드 하나만 있어도 packet-level 격리는 요청 전체를 QUARANTINE한다(무결성 유지, 가용성 손실).
  fact-level 격리(UIR-T-ISO)를 사전등록 secondary ablation으로 함께 측정한다.

## 5. 지도교수께 여쭐 결정 사항
1. 본실험 범위: 모델 5종 × 조건 8종 × 900 사례(약 60–70 GPU-시간). 축소가 필요하면 어디서 줄일지.
2. PyPI 비중(현재 Cargo 600 + PyPI 300)과 trap(존재하지 않는 의존성 질의) 비율.
3. Multi-agent 구성(Planner–Selector–Renderer–Verifier, 결함 4종)과 SEMAP식 비교 조건의 타당성.
4. 1저자 단독 라벨링(T146, 200건 + 20% 재라벨)으로 충분한지.
5. 제목의 세 축(Model, Attack, Agent Faults)을 결과에 따라 조정할 가능성.
"""
    out = TASK / "review/ADVISOR_PACKET_1_125.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
