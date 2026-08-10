## 온실 냉난방 시뮬레이션 엔진의 "함수형 API" - 대시보드/API 서버가 환경변수를 직접 건드리지 않고
## Python 함수 호출 하나로 시뮬레이션을 돌릴 수 있게 감싸는 래퍼.
##
## 왜 함수 내부에서도 env var를 쓰는가: 물리 엔진(Gimje_EPW_preprocess.py)은 ~1200줄짜리 top-level
## 스크립트로, import되는 순간 8760시간 시뮬레이션이 그대로 실행되는 구조다(export_sim_results.py 등
## 기존 스크립트들이 전부 이 방식에 의존). env var를 프로세스 전역에서 직접 설정하면 여러 요청이
## 동시에 들어왔을 때 값이 서로 섞이는 문제가 생기므로(동시성 문제), 호출마다 서브프로세스를 새로
## 띄워(_simulation_worker.py) 완전히 격리한다 - 각 호출은 자기만의 프로세스/메모리 공간을 가지므로
## 여러 사용자가 동시에 다른 온실을 계산해도 서로 절대 섞이지 않는다.
## 대신 호출부(caller)는 env var를 전혀 몰라도 되고, run_simulation(region=.., crop_type=.., ...)
## 처럼 평범한 Python 함수 호출만 하면 된다 - 이게 이번 리팩토링의 핵심 목적.
##
## 물리 엔진 자체(Gimje_EPW_preprocess.py)의 에너지수지/생장모델 수식은 건드리지 않았다 - 이미 실측
## 2사이트로 검증된 코드라 건드리는 리스크를 피하고, 그 위에 얇은 함수형 API만 새로 씌운 것이다.
## 유일한 예외는 정식일 기반 기상데이터 회전(1-2절, SIM_TRANSPLANT_MONTH/DAY) - 이건 물리식이 아니라
## 입력 데이터 순서만 바꾸는 로직이고, 기본값(1/1)에선 무동작이라 기존 검증 결과에 영향 없다.

import os
import sys
import json
import calendar
import subprocess
import tempfile
import uuid
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
WORKER_SCRIPT = os.path.join(PROJECT_DIR, '_simulation_worker.py')

# ============================================================
# 지역 -> TMY EPW 파일 매핑 (대시보드의 "지역 선택" 입력이 여기로 연결됨)
# tmy_data/ 폴더에 실제로 받아둔 28개 지역만 포함. 새 지역을 추가하려면 파일을 넣고 여기 한 줄만
# 추가하면 된다(run_multiregion_tmy.py의 배치 파이프라인과 동일한 파일들을 공유).
# ============================================================
REGION_TMY_MAP = {
    '전주': 'KOR_CB_Jeonju.471460_TMYx.2011-2025.epw',
    '고창': 'KOR_CB_Gochang.471720_TMYx.2011-2025.epw',
    '군산': 'KOR_CB_Gunsan.471400_TMYx.2011-2025.epw',
    '정읍': 'KOR_CB_Jeongeup.471710_TMYx.2011-2025.epw',
    '남원': 'KOR_CB_Namwon.471730_TMYx.2011-2025.epw',
    '진도': 'KOR_CN_Jindo.WS.471750_TMYx.2011-2025.epw',
    '목포': 'KOR_CN_Mokpo.471650_TMYx.2011-2025.epw',
    '순천': 'KOR_CN_Suncheon.WS.471740_TMYx.2011-2025.epw',
    '청주': 'KOR_HB_Cheongju.WS.471310_TMYx.2011-2025.epw',
    '보령': 'KOR_HN_Boryeong.471500_TMYx.2011-2025.epw',
    '천안': 'KOR_HN_Cheonan.471450_TMYx.2011-2025.epw',
    '서산': 'KOR_HN_Seosan.WS.471290_TMYx.2011-2025.epw',
    '인천': 'KOR_IN_Incheon.WS.471120_TMYx.2011-2025.epw',
    '안동': 'KOR_KB_Andong.WS.471360_TMYx.2011-2025.epw',
    '구미': 'KOR_KB_Gumi.471540_TMYx.2011-2025.epw',
    '포항': 'KOR_KB_Pohang.WS.471380_TMYx.2011-2025.epw',
    '상주': 'KOR_KB_Sangju.WS.471370_TMYx.2011-2025.epw',
    '울진': 'KOR_KB_Uljin.WS.471300_TMYx.2011-2025.epw',
    '수원': 'KOR_KG_Suwon.WS.471190_TMYx.2011-2025.epw',
    '광주': 'KOR_KJ_Gwangju.471560_TMYx.2011-2025.epw',
    '거창': 'KOR_KN_Geochang.WS.471570_TMYx.epw',
    '진주': 'KOR_KN_Jinju.WS.471920_TMYx.2011-2025.epw',
    '통영': 'KOR_KN_Tongyeong.WS.471620_TMYx.2011-2025.epw',
    '부산': 'KOR_PU_Busan-Daecheongdong.WS.471590_TMYx.2011-2025.epw',
    '서울': 'KOR_SO_Seoul.WS.471080_TMYx.2011-2025.epw',
    '대구': 'KOR_TG_Daegu.471430_TMYx.2011-2025.epw',
    '대전': 'KOR_TJ_Daejeon.WS.471330_TMYx.2011-2025.epw',
    '울산': 'KOR_UL_Ulsan.471520_TMYx.2011-2025.epw',
    '제주': 'KOR_CJ_Jeju.WS.471840_TMYx.2011-2025.epw',
}

# ============================================================
# 피복재 물성 - 두 사용자 제공 표를 결합한 것.
#   표1(재질+두께 -> 열관류율 W/m2-K): "난방부하계수(kcal/h-m2-degC)" 컬럼은 열관류율에 단위환산
#   (1W=0.86kcal/h)만 한 값이라 같은 정보(예: PE(0.08) 6.6*0.86=5.68≈5.7) - 열관류율만 쓴다.
#   표2(재질 계열 -> 투과율/방사율, 두께 무관): 무처리 기본방사율과 IR차단(보온) 처리 시 방사율이
#   따로 있다 - PO필름 IR차단값(0.084)이 기존 eps_i 기본값(Kim et al. 2025 Table 2)과 정확히
#   일치해, 그 출처가 "IR차단 처리된 PO필름"이었음을 확인해준다. 유리/불소필름/PC/PET은 IR차단
#   제품이 따로 없어(해당없음) 기본방사율만 쓴다.
#   PC/PET은 열관류율(단층 기준)까지 확보되어 이제 완전하다. 단, PC의 투과율(0.80)은 원래 "복층
#   기준"으로 받은 값인데 열관류율은 "단층" 기준이라(단층이면 실제 투과율은 더 높을 수 있음) 약간
#   안 맞을 수 있다는 점은 남겨둔다.
# ============================================================
FILM_OPTICAL_TABLE = {
    # material_family: (투과율 tau, 기본방사율 eps_base, IR차단 처리 시 방사율 eps_ir_treated 또는 None)
    'PE': (0.87, 0.75, 0.15),
    'PO': (0.90, 0.80, 0.084),
    'PVC': (0.89, 0.85, 0.30),
    'EVA': (0.90, 0.80, 0.20),
    '유리': (0.90, 0.90, None),
    '불소필름': (0.93, 0.82, None),
    'PC': (0.80, 0.88, None),      # 투과율은 복층 기준값을 단층에도 잠정 사용(위 주석 참조)
    'PET': (0.88, 0.85, None),
}

# 필름 이름(두께 포함) -> (재질 계열, 열관류율 U_day). 재질 계열로 FILM_OPTICAL_TABLE에서 투과율/방사율을 찾는다.
FILM_TYPE_TABLE = {
    'PE필름(0.08)': ('PE', 6.6),
    'PE필름(0.10)': ('PE', 6.2),
    'PE필름(0.15)': ('PE', 5.6),
    'PO필름(0.08)': ('PO', 6.0),
    'PO필름(0.10)': ('PO', 5.2),
    'PO필름(0.15)': ('PO', 4.4),
    'EVA필름(0.10)': ('EVA', 6.2),
    'EVA필름(0.08)': ('EVA', 6.4),
    'EVA필름(0.15)': ('EVA', 6.6),
    'PVC': ('PVC', 6.6),
    '유리': ('유리', 6.2),
    '불소필름': ('불소필름', 6.6),
    'PC(단층)': ('PC', 5.3),
    'PET필름(단층)': ('PET', 5.6),
}

# 야간 보온커튼 열관류율 비율 - Gimje_EPW_preprocess.py의 GREENHOUSE_CONFIG 기본값
# (U_cover=4.5 주간 / U_cover_night=2.0 야간, 보온커튼 적용 시 열손실이 절반 이하로 줄어듦)에서
# 그대로 가져온 비율이다. 이 비율(2.0/4.5)은 검증되지 않은 추정치가 아니라, 실측 2사이트
# (validate_model.py의 Tomato2/Tomato3, 실제 온도로 R2 검증됨)가 SIM_U_COVER_NIGHT을 따로
# 지정하지 않아 그대로 적용받은, 실측 검증에 실제로 쓰인 값이다.
# 한때 simulate.py가 이 값을 무시하고 SIM_U_COVER_NIGHT=SIM_U_COVER(주야간 동일)로 강제한 적이
# 있었는데, 그 결과 API/대시보드가 산출하는 난방부하가 실제 농가 조사치(KREI 2014, 촉성재배
# 토마토 10a당 경유 2,752~3,855L)보다 15~20배 크게 나오는 문제가 있어 이 비율로 복원한다.
NIGHT_CURTAIN_U_RATIO = 2.0 / 4.5


def _resolve_film_properties(film_type: str, ir_treated: bool):
    """필름별 주간 열관류율(U_day)·투과율·방사율을 반환한다. 야간 보온커튼 열관류율은
    U_day * NIGHT_CURTAIN_U_RATIO로 run_simulation()에서 계산한다(실측 검증 때 쓰인 비율,
    위 NIGHT_CURTAIN_U_RATIO 주석 참조) - 필름 종류와 무관하게 "보온커튼을 치면 열손실이
    대략 이 비율만큼 줄어든다"는 가정을 모든 필름에 동일하게 적용한다."""
    if film_type not in FILM_TYPE_TABLE:
        available = ', '.join(FILM_TYPE_TABLE)
        raise ValueError(f"알 수 없는 피복재 '{film_type}'. 사용 가능한 종류: {available}")
    material, u_day = FILM_TYPE_TABLE[film_type]
    tau, eps_base, eps_ir = FILM_OPTICAL_TABLE[material]

    if ir_treated:
        if eps_ir is None:
            raise ValueError(f"'{material}' 계열은 IR차단 처리 제품이 없습니다(해당없음). ir_treated=False로 호출하세요.")
        eps_i = eps_ir
    else:
        eps_i = eps_base

    return u_day, tau, eps_i


# ============================================================
# 난방비 추정 - 물리 계산(annual_heating_kwh)과는 분리된 후처리 단계다.
#
# 등유 단가는 계속 바뀌는 시장가격이라 하드코딩하지 않고 사용자가 조정 가능한 입력으로 둔다.
# 전기 단가는 반대로 뒀다 - 농사용 전력(을, 고압A/B)은 한전이 고시하는 표준 요금제라 사용자가
# 매번 조사해서 입력하는 게 아니라, 아래 공개 요금표를 코드에 프리셋으로 박아두고 계절(월)에 따라
# 자동으로 매핑한다. 사용자는 전기요금 관련 입력을 아예 안 해도 된다 - 대신 "농사용전력(을) 고압
# A,B" 계약을 쓴다고 가정한 것이므로(갑/저압 등 다른 계약종은 단가가 다름), 실제 계약종이 다르면
# 이 프리셋 자체를 바꿔야 정확하다(2024.11.1 기준 한전 고시 요금표 사용자 제공).
KEROSENE_CALORIFIC_VALUE_KWH_PER_L = 10.15   # [kWh/L] 등유 발열량 관행값(순발열량 기준 근사)
DEFAULT_BOILER_EFFICIENCY = 0.85              # [] 등유보일러 열효율 관행값 범위 85~90%
DEFAULT_KEROSENE_PRICE_WON_PER_L = 1300.0     # [원/L] 근사 placeholder - 실제 시세로 교체할 것
ELECTRIC_SYSTEM_COP = {
    'resistive': 1.0,     # 단순 저항식 히터 - 전기 1kWh당 열 1kWh
    'heat_pump': 3.0,     # 히트펌프 - 관행값(실제는 기종/외기온도에 따라 2~4 범위로 편차 큼)
}

# 농사용전력(을) 고압A,B 요금제 (2024.11.1 기준, 한전 고시) - 기본요금은 계약전력(kW)에 매달
# 고정 부과, 전력량요금은 계절별로 차등(여름 6~8월/겨울 11~2월이 봄가을 3~5,9~10월보다 비쌈).
AGRICULTURAL_ELECTRICITY_TARIFF = {
    'name': '농사용전력(을) 고압A,B',
    'base_charge_won_per_kw': 1210.0,
    'usage_rate_won_per_kwh': {'summer': 68.6, 'winter': 68.6, 'shoulder': 66.6},
}


def _safe_num(value: float, label: str) -> float:
    """비용 계산 결과가 NaN/Inf로 튀는 경우(0으로 나누기 등 예상 못한 입력 조합) 0으로 안전하게
    대체하고 로그를 남긴다 - 대시보드가 'NaN 원' 같은 값을 그대로 노출하는 걸 막는 안전장치."""
    if value is None or not np.isfinite(value):
        print(f"WARNING: {label} 계산값이 비정상({value})이라 0으로 대체합니다.", file=sys.stderr)
        return 0.0
    return float(value)


def _electricity_season(month: int) -> str:
    if month in (6, 7, 8):
        return 'summer'
    if month in (11, 12, 1, 2):
        return 'winter'
    return 'shoulder'    # 3,4,5,9,10월


@dataclass
class HeatingCostEstimate:
    """등유/전기 난방 비용 추정 (월별 난방부하를 각 연료 기준으로 환산한 것)."""
    kerosene_liters: float
    kerosene_cost_won: float
    electricity_kwh: float
    electricity_usage_cost_won: float     # 전력량요금(계절별 단가 x 월별 kWh 합산)
    electricity_base_charge_won: float    # 기본요금(계약전력 x 원/kW x 12개월)
    electricity_cost_won: float           # 위 둘의 합 - 프론트에서 총액만 필요하면 이거 하나면 됨
    assumptions: dict = field(default_factory=dict)   # 실제 적용된 단가/효율/요금제 기록(투명성용)


def estimate_heating_cost(
    monthly_heating_kwh: dict,
    heating_capacity_kw: float,
    kerosene_price_won_per_l: float = DEFAULT_KEROSENE_PRICE_WON_PER_L,
    boiler_efficiency: float = DEFAULT_BOILER_EFFICIENCY,
    electric_system_type: str = 'resistive',
    electric_cop: float = None,
) -> HeatingCostEstimate:
    """월별 난방부하(kWh, 온실에 전달돼야 하는 열량)를 등유/전기 각각 기준으로 소요량·비용으로 환산한다.

    monthly_heating_kwh: {실제 달력월(1~12): 그 달의 난방부하 kWh} - 전기요금 계절별 단가 매핑에 필요.
    heating_capacity_kw: [kW] 난방설비 최대 열출력(순수 열량 기준, 전기 소비량 아님) - 보통
        heating_capacity_w_per_m2 x a_floor로 근사. 전기식 계약전력(기본요금 계산용)은 이 값을
        그대로 쓰지 않고 COP로 나눈다 - 히트펌프는 열출력만큼의 전기를 끌어오지 않고 그보다 훨씬
        적은 전기(=열출력/COP)로 같은 열량을 내기 때문에, 열출력을 그대로 계약전력으로 쓰면 기본요금이
        COP배만큼 부풀려진다(예: COP=3이면 3배 과대추정). 전력량요금과 동일한 COP로 나눠 일관성을 맞춘다.
    electric_system_type: 'resistive'(단순 저항식 히터) 또는 'heat_pump'(히트펌프).
    electric_cop: 직접 지정하면 electric_system_type 기본 COP 대신 이 값을 쓴다.
    """
    if electric_system_type not in ELECTRIC_SYSTEM_COP and electric_cop is None:
        available = ', '.join(ELECTRIC_SYSTEM_COP)
        raise ValueError(f"electric_system_type은 {available} 중 하나이거나 electric_cop을 직접 지정해야 합니다.")
    cop = electric_cop if electric_cop is not None else ELECTRIC_SYSTEM_COP[electric_system_type]

    annual_heating_kwh = sum(monthly_heating_kwh.values())
    kerosene_liters = annual_heating_kwh / (KEROSENE_CALORIFIC_VALUE_KWH_PER_L * boiler_efficiency)
    kerosene_cost_won = kerosene_liters * kerosene_price_won_per_l

    electricity_kwh = annual_heating_kwh / cop
    tariff = AGRICULTURAL_ELECTRICITY_TARIFF
    electricity_usage_cost_won = sum(
        (heating_kwh_m / cop) * tariff['usage_rate_won_per_kwh'][_electricity_season(month)]
        for month, heating_kwh_m in monthly_heating_kwh.items()
    )
    contracted_kw = heating_capacity_kw / cop    # 전기 입력 기준 계약전력 (열출력이 아니라 전력 소비 기준)
    electricity_base_charge_won = contracted_kw * tariff['base_charge_won_per_kw'] * 12
    electricity_cost_won = electricity_usage_cost_won + electricity_base_charge_won

    return HeatingCostEstimate(
        kerosene_liters=_safe_num(kerosene_liters, 'kerosene_liters'),
        kerosene_cost_won=_safe_num(kerosene_cost_won, 'kerosene_cost_won'),
        electricity_kwh=_safe_num(electricity_kwh, 'electricity_kwh'),
        electricity_usage_cost_won=_safe_num(electricity_usage_cost_won, 'electricity_usage_cost_won'),
        electricity_base_charge_won=_safe_num(electricity_base_charge_won, 'electricity_base_charge_won'),
        electricity_cost_won=_safe_num(electricity_cost_won, 'electricity_cost_won'),
        assumptions={
            'kerosene_calorific_value_kwh_per_l': KEROSENE_CALORIFIC_VALUE_KWH_PER_L,
            'boiler_efficiency': boiler_efficiency,
            'kerosene_price_won_per_l': kerosene_price_won_per_l,
            'electric_system_type': electric_system_type,
            'electric_cop': cop,
            'electricity_tariff': tariff['name'],
            'electricity_base_charge_won_per_kw': tariff['base_charge_won_per_kw'],
            'electricity_usage_rate_won_per_kwh': tariff['usage_rate_won_per_kwh'],
            'heating_capacity_kw': heating_capacity_kw,
            'contracted_kw_assumption': contracted_kw,
        },
    )


@dataclass
class SimulationResult:
    """run_simulation()의 반환값. hourly는 8760(또는 입력 기상 길이)행짜리 시간별 DataFrame."""
    hourly: pd.DataFrame              # columns: Troom(degC), RHindoor(%), qHeating(W), qCooling(W), index=datetime
    monthly: pd.DataFrame             # index=month(1~12), 정식월부터 시작하는 재배 순서로 정렬됨.
                                       # columns: heating_kWh, cooling_kWh(+ per m2), cultivation_year_offset(0/1)
    annual_heating_kwh: float
    annual_cooling_kwh: float
    peak_heating_kw: float
    peak_cooling_kw: float
    a_floor: float
    a_cover: float
    volume_house: float
    crop_type: str
    troom_min_c: float
    troom_max_c: float
    lat: float = None
    lon: float = None
    heating_cost: HeatingCostEstimate = None
    heat_loss_breakdown_kwh: dict = field(default_factory=dict)   # {conduction, radiation, ground, ventilation} kWh/년
    resolved_config: dict = field(default_factory=dict)   # 이 호출에 실제로 적용된 파라미터 전체 기록


def run_simulation(
    region: str = None,
    epw_file: str = None,
    crop_type: str = 'Tomato',
    a_floor: float = 918.3,
    span_width: float = 7.0,
    n_span: int = 5,
    h_eave: float = 3.0,
    h_ridge: float = 5.0,
    film_type: str = 'PO필름(0.15)',
    ir_treated: bool = True,
    heating_capacity_w_per_m2: float = 200.0,
    has_shading_screen: bool = True,
    shading_rate: float = 0.5,
    greenhouse_axis_deg: float = 0.0,
    transplant_month: int = 1,
    transplant_day: int = 1,
    kerosene_price_won_per_l: float = DEFAULT_KEROSENE_PRICE_WON_PER_L,
    boiler_efficiency: float = DEFAULT_BOILER_EFFICIENCY,
    electric_system_type: str = 'resistive',
    electric_cop: float = None,
    python_executable: str = None,
    timeout: float = 60.0,
    **advanced_overrides,
) -> SimulationResult:
    """온실 냉난방 시뮬레이션을 1회 실행한다.

    사용자 입력용 파라미터:
        region: REGION_TMY_MAP의 키(예: '군산'). epw_file을 직접 주면 이 값은 무시된다.
        epw_file: TMY EPW 파일 경로를 직접 지정 (region보다 우선).
        crop_type: 'Tomato' 또는 'Lettuce'.
        a_floor: [m2] 재배(바닥)면적.
        span_width: [m] 개별 스팬(동) 폭.
        n_span: [] 연동 동수.
        h_eave: [m] 측고.
        h_ridge: [m] 동고.
        film_type: FILM_TYPE_TABLE의 키(예: 'PO필름(0.10)', '유리'). 열관류율 + 재질별 투과율/방사율을 결정.
        ir_treated: 적외선(IR) 차단 처리 필름 여부. True면 방사율이 크게 낮아져(예: PO 0.80->0.084)
            장파복사 손실이 크게(약 53%) 줄어든다 - 사용자 제공 표 기준. 유리/불소필름/PC/PET은
            처리 제품이 없어 반드시 False여야 한다. (야간 보온커튼에 의한 열관류율 감소는
            NIGHT_CURTAIN_U_RATIO로 자동 적용됨 - 필요하면 advanced_overrides의
            SIM_U_COVER_NIGHT으로 직접 다른 값을 지정 가능)
        heating_capacity_w_per_m2: [W/m2] 난방설비 최대 방열용량 (보일러 용량 등 실제 설비 기준).
        has_shading_screen: 차광막 유무. False면 일사량과 무관하게 차광을 전혀 안 함(여름철 냉방부하 증가).
        shading_rate: [0~1] 차광막 가동 시 차단율. has_shading_screen=True일 때만 적용(가동 기준
            일사량 250W/m2는 SIM_I_SHADING_THRESHOLD로 별도 조정 가능, 여기선 노출 안 함).
        greenhouse_axis_deg: [deg] 온실 장축의 나침반 방위각(0=남북축). 풍압계수(Cp) 계산의 입사각
            기준이 되어, 같은 바람이라도 온실 방향에 따라 환기/침기 손실이 달라진다.
        transplant_month, transplant_day: 정식(모종을 심는 날)의 월/일 (연도는 안 받는다 - TMY는
            특정 연도가 아닌 "전형적 1년 패턴"이라 연도 지정이 의미 없다). 작물 생장모델은 항상
            이 시점을 "정식 직후 어린 모종" 상태로 초기화하므로, 실제 정식일과 다르면(예: 기본값
            1/1인데 실제로는 8~9월 촉성재배) 난방부하가 큰 겨울철에 캐노피 상태가 실제와 어긋난다.
            기본값 1/1은 기존 동작과 완전히 동일(회전 없음).
        kerosene_price_won_per_l: [원/L] 등유 단가 - 시장가격이라 기본값은 근사치, 실사용시 갱신 권장.
        boiler_efficiency: [0~1] 등유보일러 열효율.
        electric_system_type: 'resistive'(저항식 히터, COP 1.0) 또는 'heat_pump'(히트펌프, COP 3.0 관행값).
            전기 단가는 입력받지 않는다 - 농사용전력(을) 고압A,B 고시 요금제(AGRICULTURAL_ELECTRICITY_TARIFF)를
            프리셋으로 자동 적용해 계절별(여름/겨울 68.6원, 봄가을 66.6원/kWh) 단가와 기본요금(계약전력당
            1,210원/kW×12개월, 계약전력은 heating_capacity_w_per_m2×a_floor로 근사)까지 계산한다.
        electric_cop: 직접 지정하면 electric_system_type 기본 COP 대신 이 값을 사용.

    전문가용(선택): advanced_overrides로 원하는 만큼 SIM_* 환경변수를 그대로 전달할 수 있다.
        예: run_simulation(region='군산', SIM_C_LEAKAGE=2e-4, SIM_Q_COOLING_MAX=80.0)
        (Gimje_EPW_preprocess.py 상단에 정의된 모든 SIM_* 스위치가 대상)

    반환값: SimulationResult (시간별/월별 결과 + 요약 통계)
    """
    if region is None and epw_file is None:
        raise ValueError("region 또는 epw_file 중 하나는 반드시 지정해야 합니다.")
    if epw_file is None:
        if region not in REGION_TMY_MAP:
            available = ', '.join(sorted(REGION_TMY_MAP))
            raise ValueError(f"알 수 없는 지역 '{region}'. 사용 가능한 지역: {available}")
        epw_file = os.path.join('tmy_data', REGION_TMY_MAP[region])
    if crop_type not in ('Tomato', 'Lettuce'):
        raise ValueError(f"crop_type은 'Tomato' 또는 'Lettuce'만 가능합니다 (입력값: {crop_type!r}).")
    if not (1 <= transplant_month <= 12):
        raise ValueError(f"transplant_month는 1~12여야 합니다 (입력값: {transplant_month!r}).")
    _days_in_month = calendar.monthrange(2023, transplant_month)[1]    # 2023=평년, 윤년 2/29는 애초에 대상 아님
    if not (1 <= transplant_day <= _days_in_month):
        raise ValueError(f"transplant_day가 {transplant_month}월 범위를 벗어났습니다 (입력값: {transplant_day!r}).")

    u_cover, tau_cover, eps_i = _resolve_film_properties(film_type, ir_treated)
    effective_shading_rate = shading_rate if has_shading_screen else 0.0

    resolved_config = {
        'region': region, 'epw_file': epw_file, 'crop_type': crop_type,
        'a_floor': a_floor, 'span_width': span_width, 'n_span': n_span,
        'h_eave': h_eave, 'h_ridge': h_ridge,
        'film_type': film_type, 'ir_treated': ir_treated,
        'u_cover': u_cover, 'u_cover_night': u_cover * NIGHT_CURTAIN_U_RATIO,
        'tau_cover': tau_cover, 'eps_i': eps_i,
        'heating_capacity_w_per_m2': heating_capacity_w_per_m2,
        'has_shading_screen': has_shading_screen, 'shading_rate': effective_shading_rate,
        'greenhouse_axis_deg': greenhouse_axis_deg,
        'transplant_month': transplant_month, 'transplant_day': transplant_day,
        **advanced_overrides,
    }

    env = os.environ.copy()
    env['SIM_ACTUATOR_MODE'] = advanced_overrides.pop('SIM_ACTUATOR_MODE', 'RULE_BASED')
    env['SIM_EPW_FILE'] = epw_file
    env['SIM_CROP_TYPE'] = crop_type
    env['SIM_A_FLOOR'] = str(a_floor)
    env['SIM_SPAN_WIDTH'] = str(span_width)
    env['SIM_N_SPAN'] = str(n_span)
    env['SIM_H_EAVE'] = str(h_eave)
    env['SIM_H_RIDGE'] = str(h_ridge)
    env['SIM_U_COVER'] = str(u_cover)
    env['SIM_U_COVER_NIGHT'] = str(u_cover * NIGHT_CURTAIN_U_RATIO)    # 실측 검증 때 쓰인 야간 보온커튼 비율 복원
    env['SIM_TAU_COVER'] = str(tau_cover)
    env['SIM_EPS_I'] = str(eps_i)
    env['SIM_Q_HEATING_MAX_CAP_PER_AREA'] = str(heating_capacity_w_per_m2)
    env['SIM_SHADING_RATE'] = str(effective_shading_rate)
    env['SIM_GREENHOUSE_AXIS_DEG'] = str(greenhouse_axis_deg)
    env['SIM_TRANSPLANT_MONTH'] = str(transplant_month)
    env['SIM_TRANSPLANT_DAY'] = str(transplant_day)
    for key, value in advanced_overrides.items():
        if not key.startswith('SIM_'):
            raise ValueError(f"advanced_overrides의 키는 'SIM_'으로 시작해야 합니다 (입력값: {key!r}).")
        env[key] = str(value)

    # 동시 호출 간 결과파일 충돌 방지 - 매 호출마다 고유한 임시 CSV 경로 사용.
    result_csv = os.path.join(tempfile.gettempdir(), f'sim_result_{uuid.uuid4().hex}.csv')
    env['SIM_RESULT_CSV'] = result_csv

    py = python_executable or sys.executable
    try:
        proc = subprocess.run(
            [py, WORKER_SCRIPT], cwd=PROJECT_DIR, env=env,
            capture_output=True, text=True, encoding='utf-8', timeout=timeout,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"시뮬레이션 실행 실패:\n{proc.stderr[-3000:]}")

        result_lines = [l for l in proc.stdout.splitlines() if l.startswith('RESULT_JSON:')]
        if not result_lines:
            raise RuntimeError(f"RESULT_JSON을 찾지 못했습니다.\nstdout(tail): {proc.stdout[-1000:]}\nstderr(tail): {proc.stderr[-1000:]}")
        summary = json.loads(result_lines[0][len('RESULT_JSON:'):])

        hourly = pd.read_csv(result_csv, parse_dates=['datetime'], index_col='datetime')
    finally:
        if os.path.exists(result_csv):
            os.remove(result_csv)

    # ------------------------------------------------------------------
    # 수치 폭주 방지 안전장치 - 물리식(Gimje_EPW_preprocess.py) 자체는 건드리지 않고, 그 결과값에만
    # 적용하는 후처리 클램프다. 정상적인 계산에서는 절대 걸릴 일이 없는 범위지만(온실 실내온도가
    # -30~60도를 벗어나거나 난방/냉방부하가 음수가 되는 건 물리적으로 불가능), 극단적인 입력 조합이나
    # 솔버 미수렴으로 튀는 경우 대시보드에 비현실적인 숫자가 그대로 노출되는 걸 막는다.
    _num_cols = ['Troom', 'RHindoor', 'qHeating', 'qCooling']
    if hourly[_num_cols].isin([np.inf, -np.inf]).any().any() or hourly[_num_cols].isna().any().any():
        print("WARNING: 시간별 결과에 NaN/Inf 값이 감지되어 0으로 대체합니다.", file=sys.stderr)
        hourly[_num_cols] = hourly[_num_cols].replace([np.inf, -np.inf], np.nan).fillna(0.0)
    hourly['Troom'] = hourly['Troom'].clip(lower=-30.0, upper=60.0)
    hourly['qHeating'] = hourly['qHeating'].clip(lower=0.0)
    hourly['qCooling'] = hourly['qCooling'].clip(lower=0.0)

    summary['troom_min_c'] = float(hourly['Troom'].min())
    summary['troom_max_c'] = float(hourly['Troom'].max())
    for _k in ('annual_heating_kwh', 'annual_cooling_kwh'):
        summary[_k] = _safe_num(summary[_k], _k)
        summary[_k] = max(0.0, summary[_k])
    summary['annual_heating_kwh_per_m2'] = summary['annual_heating_kwh'] / summary['A_floor']
    summary['annual_cooling_kwh_per_m2'] = summary['annual_cooling_kwh'] / summary['A_floor']

    # 피크 부하는 클램프된 hourly 배열에서 다시 계산한다(워커가 보낸 원시값 대신 - 위 클램프와
    # 동일한 소스에서 일관되게 뽑기 위함). 설비 방열용량 이내로 이미 상한이 걸려있는 값이라
    # 별도 클램프는 필요 없다.
    summary['peak_heating_kw'] = float(hourly['qHeating'].max()) / 1000.0
    summary['peak_cooling_kw'] = float(hourly['qCooling'].max()) / 1000.0

    _loss_breakdown = summary.get('heat_loss_breakdown_kwh') or {}
    summary['heat_loss_breakdown_kwh'] = {
        k: max(0.0, _safe_num(v, f'heat_loss_breakdown_kwh.{k}')) for k, v in _loss_breakdown.items()
    }

    monthly = hourly.groupby(hourly.index.month).apply(
        lambda g: pd.Series({
            'heating_kWh': (g['qHeating'] * (1.0 / 1000.0)).sum(),
            'cooling_kWh': (g['qCooling'] * (1.0 / 1000.0)).sum(),
        }),
        include_groups=False,
    )
    monthly.index.name = 'month'
    monthly['heating_kWh_per_m2'] = monthly['heating_kWh'] / summary['A_floor']
    monthly['cooling_kWh_per_m2'] = monthly['cooling_kWh'] / summary['A_floor']

    # 정식월부터 시작하는 재배 순서로 재정렬 (예: 9월 정식이면 9,10,11,12,1,...,8월 순).
    # cultivation_year_offset: 0=정식한 해에 속한 달, 1=해를 넘겨 다음 해로 이어진 달.
    month_order = [((transplant_month - 1 + i) % 12) + 1 for i in range(12)]
    monthly = monthly.reindex(month_order)
    monthly['cultivation_year_offset'] = [0 if m >= transplant_month else 1 for m in month_order]

    monthly_heating_kwh = {int(m): float(v) for m, v in monthly['heating_kWh'].items()}
    heating_capacity_kw = heating_capacity_w_per_m2 * a_floor / 1000.0
    heating_cost = estimate_heating_cost(
        monthly_heating_kwh,
        heating_capacity_kw,
        kerosene_price_won_per_l=kerosene_price_won_per_l,
        boiler_efficiency=boiler_efficiency,
        electric_system_type=electric_system_type,
        electric_cop=electric_cop,
    )

    return SimulationResult(
        hourly=hourly,
        monthly=monthly,
        annual_heating_kwh=summary['annual_heating_kwh'],
        annual_cooling_kwh=summary['annual_cooling_kwh'],
        peak_heating_kw=summary['peak_heating_kw'],
        peak_cooling_kw=summary['peak_cooling_kw'],
        a_floor=summary['A_floor'],
        a_cover=summary['A_cover'],
        volume_house=summary['volumeHouse'],
        crop_type=summary['crop_type'],
        troom_min_c=summary['troom_min_c'],
        troom_max_c=summary['troom_max_c'],
        lat=summary.get('lat'),
        lon=summary.get('lon'),
        heating_cost=heating_cost,
        heat_loss_breakdown_kwh=summary['heat_loss_breakdown_kwh'],
        resolved_config=resolved_config,
    )


if __name__ == '__main__':
    # 간단한 동작 확인 예시
    result = run_simulation(region='군산', crop_type='Tomato', a_floor=918.3)
    print(f"군산 / {result.crop_type} / A_floor={result.a_floor}m2")
    print(f"연간 난방 {result.annual_heating_kwh:,.0f} kWh ({result.annual_heating_kwh/result.a_floor:.1f} kWh/m2)")
    print(f"연간 냉방 {result.annual_cooling_kwh:,.0f} kWh ({result.annual_cooling_kwh/result.a_floor:.1f} kWh/m2)")
    print(result.monthly.round(1))
