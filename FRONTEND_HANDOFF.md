# 프론트엔드 전달 문서

온실 냉난방 시뮬레이션 API 연동 가이드. 이 문서와 `openapi.json` 외에는 **이 저장소의 다른 파이썬
코드를 보거나 실행할 필요가 없습니다.** 모델(물리식)은 계속 바뀔 수 있지만, 아래 계약(요청/응답
필드)이 유지되는 한 프론트엔드 코드는 영향을 받지 않습니다.

## 지금 상태

- 아직 어디에도 배포 안 함 (Railway 등은 추후 별도 진행)
- 로컬에서 서버를 직접 띄워서 연동 개발/테스트 가능
- 배포 전이라도 `openapi.json` 스펙 파일만으로 타입/클라이언트 코드 생성 가능 (서버 안 띄워도 됨)

## 전달하는 파일

1. **`openapi.json`** — API 명세 (OpenAPI 3.x). 여기서 타입/호출 코드를 생성해서 쓰세요.
   ```bash
   npx openapi-typescript openapi.json -o src/api/types.ts
   # 또는 orval, openapi-generator 등 선호하는 도구 사용
   ```
2. **`api_server.py`** — 참고용 서버 코드 (로컬 실행 시 필요, 안 봐도 연동엔 지장 없음)
3. 이 문서

## 로컬에서 실제 서버 띄워보기 (선택)

```bash
# Python 3.11 + fastapi, uvicorn, pydantic, pandas, numpy, pvlib, CoolProp 설치된 환경에서
uvicorn api_server:app --reload --port 8000
```
- 대화형 문서: http://localhost:8000/docs (여기서 직접 요청 날려볼 수 있음)
- 스펙: http://localhost:8000/openapi.json (레포에 첨부한 것과 동일 내용)

## 엔드포인트 요약

### `GET /api/v1/options`
드롭다운 채우는 용도. 지역/피복재 목록을 반환. **작물종은 선택지가 없습니다 — 이 API는 토마토(촉성재배) 전용으로 만들어졌고, 다른 작물은 지원하지 않습니다.**
```json
{
  "regions": ["거창", "고창", ..., "군산", ...],
  "film_types": ["PE필름(0.08)", ..., "유리", "PC(단층)", "PET필름(단층)"],
  "electric_system_types": ["resistive", "heat_pump"]
}
```

### `POST /api/v1/simulate`
실제 계산 실행. **응답까지 3~5초 정도 걸립니다** (로딩 스피너 필요, 별도 비동기/폴링 불필요한 속도).

**요청 예시** (필드 전부 기본값이 있어서, `region`만 필수. `crop_type` 필드는 없습니다 — 토마토 고정):
```json
{
  "region": "군산",
  "a_floor": 918.3,
  "span_width": 7.0,
  "n_span": 5,
  "h_eave": 3.0,
  "h_ridge": 5.0,
  "film_type": "PO필름(0.15)",
  "ir_treated": true,
  "heating_capacity_w_per_m2": 200.0,
  "has_shading_screen": true,
  "shading_rate": 0.5,
  "greenhouse_axis_deg": 0.0,
  "transplant_month": 9,
  "transplant_day": 1,
  "kerosene_price_won_per_l": 1300.0,
  "boiler_efficiency": 0.85,
  "electric_system_type": "resistive",
  "electric_cop": null,
  "include_hourly": false
}
```
- `kerosene_price_won_per_l`: 실시간 시세로 사용자가 직접 바꿀 수 있는 단가 입력값 — 프론트에서 하드코딩하지 말고 편집 가능한 필드로 노출할 것 (기본값은 근사치일 뿐). 등유는 한전 요금표 같은 공개 고시가가 없어 계속 사용자 입력으로 남아있습니다.
- **전기 단가는 입력 필드가 아예 없습니다.** 농사용전력(을) 고압A,B 한전 고시 요금제를 코드에 프리셋으로 넣어서 계절(월)에 따라 자동 적용합니다 — 사용자가 전기요금이나 계약종류를 고를 필요가 없습니다. 상세 단가는 응답의 `heating_cost.assumptions`에서 확인 가능합니다.
- `electric_system_type`: `"resistive"`(저항식 히터, 효율 ~100%) 또는 `"heat_pump"`(히트펌프, COP ~300%). 둘 중 사용자가 선택.
- `electric_cop`: 지정하면 `electric_system_type`의 기본 COP 대신 이 값을 사용(효율을 직접 편집하고 싶을 때). 보통은 `null`로 두고 `electric_system_type`만 선택.
- `transplant_month` / `transplant_day`: 정식(모종을 심는 날)의 월/일. **연도는 안 받습니다** — 기후 데이터가 특정 연도가 아니라 "전형적인 1년 패턴"(TMY)이라 연도 지정이 의미가 없습니다. 기본값 1월 1일은 기존 동작과 완전히 동일합니다. 예를 들어 촉성재배 토마토처럼 8~9월에 심는 경우 `transplant_month: 9, transplant_day: 1`로 보내면, 겨울철(난방부하가 가장 큰 시기)에 모델이 이미 다 자란 캐노피 상태로 계산합니다(정식일을 1월로 고정하면 겨울에도 여전히 "막 심은 어린 모종"으로 계산되어 실제와 어긋남).

**응답 예시** (일부 생략):
```json
{
  "annual_heating_kwh": 289840.5,
  "annual_cooling_kwh": 18105.9,
  "annual_heating_kwh_per_m2": 315.6,
  "annual_cooling_kwh_per_m2": 19.7,
  "monthly": [
    {"month": 9, "heating_kwh": 1831.5, "cooling_kwh": 1343.7, "heating_kwh_per_m2": 2.0, "cooling_kwh_per_m2": 1.5, "cultivation_year_offset": 0},
    {"month": 10, "heating_kwh": 9450.1, "cooling_kwh": 0.0, "heating_kwh_per_m2": 10.3, "cooling_kwh_per_m2": 0.0, "cultivation_year_offset": 0},
    ...
    {"month": 12, "heating_kwh": 65626.4, "cooling_kwh": 0.0, "heating_kwh_per_m2": 71.5, "cooling_kwh_per_m2": 0.0, "cultivation_year_offset": 0},
    {"month": 1, "heating_kwh": 70921.3, "cooling_kwh": 0.0, "heating_kwh_per_m2": 77.2, "cooling_kwh_per_m2": 0.0, "cultivation_year_offset": 1},
    ...
  ],
  "a_floor": 918.3,
  "a_cover": 1573.3,
  "volume_house": 4055.9,
  "crop_type": "Tomato",
  "troom_min_c": -3.2,
  "troom_max_c": 32.8,
  "lat": 36.0,
  "lon": 126.76,
  "heating_cost": {
    "kerosene_liters": 33594.95,
    "kerosene_cost_won": 43673439.4,
    "electricity_kwh": 289840.5,
    "electricity_usage_cost_won": 19739111.0,
    "electricity_base_charge_won": 2666743.2,
    "electricity_cost_won": 22405854.2,
    "assumptions": {
      "kerosene_calorific_value_kwh_per_l": 10.15,
      "boiler_efficiency": 0.85,
      "kerosene_price_won_per_l": 1300.0,
      "electric_system_type": "resistive",
      "electric_cop": 1.0,
      "electricity_tariff": "농사용전력(을) 고압A,B",
      "electricity_base_charge_won_per_kw": 1210.0,
      "electricity_usage_rate_won_per_kwh": {"summer": 68.6, "winter": 68.6, "shoulder": 66.6},
      "heating_capacity_kw": 183.66,
      "contracted_kw_assumption": 183.66
    }
  },
  "resolved_config": { "...입력한 값 그대로 에코..." },
  "hourly": null
}
```
- `include_hourly: true`로 보내면 `hourly`에 8760개(시간별) 배열이 채워집니다 — 그래프를 시간 단위까지 그리고 싶을 때만 켜세요(응답 용량이 커집니다). 평소엔 `monthly`만 쓰면 충분합니다.
- `monthly` 배열은 **달력 1월이 아니라 정식월부터 시작하는 재배 순서**로 정렬되어 있습니다 (예: `transplant_month: 9`면 9,10,11,12,1,...,8월 순). `cultivation_year_offset`이 0→1로 바뀌는 지점이 해가 넘어가는 경계입니다 — "2025-09 ~ 2026-08"처럼 실제 두 해에 걸친 라벨을 만들고 싶으면 사용자가 정식연도를 알고 있을 테니 그 연도 + offset으로 계산하면 됩니다(API는 연도 자체를 다루지 않음).
- `troom_min_c`/`troom_max_c`: 연중 실내 최저/최고온도 — 극한값 표시에 참고.
- `a_cover`, `volume_house`: 사용자가 입력한 규격에서 자동 계산된 피복면적/체적 — 3D 표시나 검산용.
- `heating_cost`: 같은 연간 난방부하(`annual_heating_kwh`)를 등유로 충당했을 때와 전기로 충당했을 때 각각의 예상 사용량/비용. **연료를 하나 고르는 게 아니라 둘 다 항상 같이 반환**하니, 대시보드에서 두 비용을 나란히 비교 표시하면 됩니다.
  - 전기 비용은 `electricity_usage_cost_won`(전력량요금, 월별 사용량에 그 달 계절 단가를 곱해 합산)과 `electricity_base_charge_won`(기본요금, 계약전력×원/kW×12개월 — 사용량과 무관하게 매달 고정 부과)의 합입니다. 총액만 필요하면 `electricity_cost_won` 하나만 쓰면 됩니다.
  - `assumptions`엔 계산에 쓰인 단가/효율/요금제가 그대로 들어있어 "이 가정 하에 계산됨" 툴팁 등에 쓸 수 있습니다. `heating_capacity_kw`는 난방설비 열출력(`heating_capacity_w_per_m2 × a_floor`)이고, `contracted_kw_assumption`은 거기서 COP로 나눈 **전기 계약전력** 근사치입니다(`heating_capacity_kw / electric_cop`) — 저항식(COP 1.0)은 둘이 같지만, 히트펌프(COP 3.0)는 계약전력이 1/3로 줄어듭니다(같은 열량을 내는 데 필요한 전기 입력이 그만큼 적기 때문). 실제 계약전력과 다를 수 있다는 점은 툴팁에 명시하는 걸 권장합니다.

### 에러 응답
잘못된 입력(예: 없는 지역명)은 `400`, 계산 자체가 실패하면 `500`을 반환하고 항상 이 형태입니다:
```json
{ "detail": "알 수 없는 지역 'xxx'. 사용 가능한 지역: 거창, 고창, ..." }
```

## 입력 필드 참고 (요약 - 정확한 타입/제약은 openapi.json이 항상 최신입니다)

| 필드 | 타입 | 기본값 | 비고 |
|---|---|---|---|
| region | string (필수) | - | `/api/v1/options`의 regions 중 하나 |
| a_floor | number | 918.3 | m2, 0보다 커야 함 |
| span_width | number | 7.0 | m |
| n_span | integer | 5 | 1 이상 |
| h_eave | number | 3.0 | m (측고) |
| h_ridge | number | 5.0 | m (동고, h_eave보다 커야 함) |
| film_type | string | "PO필름(0.15)" | `/api/v1/options`의 film_types 중 하나 |
| ir_treated | boolean | true | 유리/불소필름/PC/PET 선택 시 반드시 false |
| heating_capacity_w_per_m2 | number | 200.0 | W/m2 |
| has_shading_screen | boolean | true | |
| shading_rate | number | 0.5 | 0~1 |
| greenhouse_axis_deg | number | 0.0 | 0~360 |
| transplant_month | integer | 1 | 1~12. 정식월 (기본값=기존과 동일, 회전 없음) |
| transplant_day | integer | 1 | 1~31. transplant_month 기준 유효한 날짜여야 함(연도 없음) |
| kerosene_price_won_per_l | number | 1300.0 | 원/L, 0보다 커야 함. 사용자가 실시간 시세로 편집 가능해야 함 |
| boiler_efficiency | number | 0.85 | 0~1 (등유보일러 열효율) |
| electric_system_type | string | "resistive" | "resistive"(저항식) 또는 "heat_pump"(히트펌프). **전기 단가 입력 필드는 없음** — 농사용전력(을) 고압A,B 요금제가 계절별로 자동 적용됨 |
| electric_cop | number \| null | null | 지정 시 electric_system_type의 기본 COP 대신 사용 (효율 직접 입력용) |
| include_hourly | boolean | false | |

## 대시보드 구성 가이드 (1차 드래프트 리뷰 반영)

1차 드래프트를 리뷰한 결과를 반영한, 입력/출력 전체 구성 가이드입니다. 아래 순서·그룹대로 만들면
API 계약과 정확히 맞습니다.

### 입력값 — 5개 그룹

**① 지역**
| 필드 | 컨트롤 | 비고 |
|---|---|---|
| region | 드롭다운 (`/api/v1/options`에서 로드) | 필수. 하드코딩된 기본값(예: 제주) 두지 말고 옵션 목록 로드 후 첫 값이나 안내문구로 대체 |

작물종은 선택 UI 자체가 필요 없습니다 — 이 시스템은 애초에 토마토(촉성재배) 전용으로 만들어졌고, API에도 `crop_type` 입력 필드가 없습니다(응답의 `crop_type`은 항상 `"Tomato"`인 참고용 출력 필드일 뿐).

**② 온실 규격**: `a_floor`, `span_width`, `n_span`, `h_eave`, `h_ridge`, `greenhouse_axis_deg` — 지금 폼 그대로 유지.

**③ 피복·설비**: `film_type`(기본값 **PO필름(0.15)**로 수정 — 지금 초안은 PE필름(0.08)로 되어있어 API 기본값과 불일치), `ir_treated`, `heating_capacity_w_per_m2`, `has_shading_screen`, `shading_rate`.

**④ 재배 시작일** — 지금 초안에 없음, 추가 필요
`transplant_month`, `transplant_day` (월/일 숫자 입력 또는 "날짜 선택기에서 연도만 숨기는" 방식). 안내문구 예: "촉성재배는 보통 8~9월 정식".

**⑤ 비용 계산 조건** — 지금 초안에 없음, 추가 필요
| 필드 | 컨트롤 |
|---|---|
| kerosene_price_won_per_l | 숫자 입력, 기본 1,300원. "실시간 시세로 조정하세요" 같은 문구로 편집 가능함을 강조 |
| boiler_efficiency | 슬라이더 0~100%, 기본 85% |
| electric_system_type | 라디오/토글 (저항식 / 히트펌프) |
| electric_cop | "고급 설정"에만 노출 — 대부분 electric_system_type만 고르면 충분 |
| (전기 단가) | **입력 필드 자체를 만들지 말 것** — 요금제가 자동 적용됨 |

### 출력값 — 중요도 순

1. **핵심 KPI**: 연간 난방/냉방 kWh + kWh/m² (지금 카드 그대로 유지)
2. **비용 비교 (신규 추가 필요)**: 등유 카드(`kerosene_liters`+`kerosene_cost_won`)와 전기 카드(`electricity_kwh`+`electricity_cost_won` 굵게, `electricity_usage_cost_won`/`electricity_base_charge_won`은 세부 내역으로 작게)를 **나란히** 배치 — 하나만 고르는 UI가 아니라 항상 둘 다 비교해서 보여주는 게 원래 의도.
3. **월별 차트**: 지금 있는 그대로 유지하되, `monthly` 배열이 **달력 1월이 아니라 정식월부터 시작하는 순서**라는 걸 X축 라벨에 반영할 것.
4. **부가 정보**: `troom_min_c`/`troom_max_c`는 그대로 노출. `a_cover`/`volume_house`는 라벨에서 `(a_cover)`같은 내부 영문 변수명은 빼고 한글 라벨만 남길 것.

### 1차 드래프트 수정 체크리스트

- [ ] 지역 기본값 하드코딩 제거, `/api/v1/options` 연동
- [ ] 필름 기본값 PE필름(0.08) → PO필름(0.15)
- [ ] 정식일(`transplant_month`/`transplant_day`) 입력 필드 추가
- [ ] **비용 계산 섹션 전체 추가** (입력 4개 + 결과 카드) — 가장 큰 누락
- [ ] "(서버 미연결·기본값)" 같은 개발자용 라벨 제거
- [ ] 아코디언의 영문 변수명 `(a_cover)` 등 제거
- [ ] 3D 트윈 지붕을 아치형(원호)으로 교체 (아래 섹션 참조)
- [ ] 입력 폼 옆 원인 불명 공백 영역 확인
- [ ] 월별 차트가 정식월 순서라는 것을 반영해서 라벨링

## 온실 지붕 형태 — 3D 시각화 시 반드시 아치형(원호)으로 그려주세요

**모델은 아치형(원호 단면) 연동 온실만 지원합니다. 양지붕형(직선 경사, gable roof)은 지원 범위가
아닙니다.** `a_cover`(피복면적), `volume_house`(체적), 그리고 그로부터 계산되는 `annual_heating_kwh`
등 모든 결과값이 지붕을 원호로 가정하고 계산됩니다 — 3D 트윈을 양지붕형(뾰족한 삼각 단면)으로 그리면
실제 계산 모델과 형상이 달라져서, 계산 결과 자체는 맞지만 화면이 사용자를 오도할 수 있습니다.

지붕 단면 곡선을 그릴 때 아래 공식을 그대로 쓰면 엔진과 정확히 일치하는 형상이 됩니다 (`h_eave`,
`h_ridge`, `span_width`는 요청에 보낸 값 그대로 사용):

```
rise = h_ridge - h_eave
r_arch = span_width² / (8 × rise) + rise / 2        // 원호 반지름
arc_angle = 2 × asin(span_width / (2 × r_arch))     // 원호가 걸치는 중심각
```

`h_eave` 높이에서 시작해 반지름 `r_arch`, 중심각 `arc_angle`인 원호를 그리고, 그 단면을 `length`(=
`a_floor / (span_width × n_span)`, 3D FIG.2에서 이미 클라이언트에서 계산하고 계신 값)만큼 압출
(extrude)하면 됩니다. Three.js면 `EllipseCurve`나 커스텀 파라메트릭 커브로 이 원호를 만들어서
`ExtrudeGeometry`에 넣는 방식이 맞습니다.

**지붕 형태를 사용자가 고를 수 있게 하는 기능(예: 양지붕형/아치형 선택지)은 넣지 않는 걸 권장합니다.**
두 가지 이유입니다: (1) 실제 계산은 항상 아치형 공식 하나로만 이루어지므로, 형태 선택지를 UI에만
추가하면 "선택은 양지붕형인데 계산은 아치형으로 됨" 같은 화면-계산 불일치가 생깁니다. (2) 양지붕형을
실제로 계산에 반영하려면 새로운 지붕면적/천공시야계수(sky view factor) 공식이 필요하고 이건 아직
실측 검증된 적이 없는 형상이라, 지금 검증된 아치형 모델과 같은 신뢰도를 보장할 수 없습니다. 실제
온실이 양지붕형인 사용자도 있겠지만, 지금 단계에선 "이 도구는 아치형(원호) 연동 온실을 기준으로
추산합니다"라고 명시하는 게 새 미검증 형상을 넣는 것보다 낫다고 판단했습니다.

## CORS

지금은 전체 허용(`*`)으로 열어뒀습니다. 실제 배포 시엔 프론트엔드 배포 도메인만 허용하도록 좁힐 예정이니, 그때 도메인 알려주세요.

## 앞으로 바뀔 수 있는 것 / 안 바뀌는 것

- **안 바뀜(계약)**: 위 요청/응답 필드 이름과 타입. 바뀌면 미리 공지합니다.
- **바뀔 수 있음(내부)**: 같은 입력에 대한 실제 계산 결과 숫자(물리 모델을 계속 검증/개선 중이라 값 자체는 업데이트될 수 있음), 계산 소요 시간.
- 필드가 새로 추가되는 건 기존 코드를 안 깨뜨리니 수시로 있을 수 있습니다 (그때마다 `openapi.json` 갱신본을 드립니다).
