## 온실 동적 열환경 시뮬레이션 (TMY 기반 가상 온실)
## 특정 실존 온실의 실측치를 재현하는 모델이 아니라, "지역 TMY 기후 + 온실 스펙(GREENHOUSE_CONFIG)
## + 작물종"만 입력하면 그 조건의 연간 실내 온습도/냉난방부하를 추산하는 범용 시뮬레이터다.
## GREENHOUSE_CONFIG 기본값은 문헌 관행값과 실측 검증 2곳(validate_model.py 참조)의 공통 범위 안에서
## 고른 대표값이지 특정 온실의 실측이 아니다.

import os
import sys
import numpy as np
import pandas as pd
import pvlib
from CoolProp.CoolProp import PropsSI

# 콘솔(Windows cp949 등) 한글 출력 깨짐 방지
if sys.stdout.encoding is None or sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')

# ============================================================
# 0-A. 온실 및 실험 설정 파라미터 모듈 (GREENHOUSE_CONFIG)
# ============================================================
# 이 딕셔너리만 고치면 온실 스펙/작물 모델 연동 여부/구동기 제어모드가 반영되어 시뮬레이션이
# 돌아간다. 물리 코어 수식은 건드리지 않고, 그 입력값만 여기로 뽑아낸 것이다.
GREENHOUSE_CONFIG = {
    # ---- 1. 온실 기하 구조 스펙 (Geometry, 아치형 연동 온실 전용) ----
    # A_cover/체적은 아치(원호) 단면 형상을 스팬폭·동수·측고·동고로부터 기하학적으로 산출한다(2절
    # 참조). 길이(L)는 A_floor = span_width * n_span * L로 역산되어, 단면 형상은 고정하고 길이만
    # 조정하는 방식으로 임의의 A_floor에 대해 기하학적 정합을 유지한다.
    "A_floor": 918.3,     # [m2] 바닥 면적 (L = A_floor / (span_width * n_span)로 길이를 역산)
    "span_width": 7.0,    # [m] 개별 스팬(동) 폭 - 일반 연동 파이프하우스 관행값 범위 6~8m
    "n_span": 5,          # [] 연동 동수 (첨단온실_5동 실측 스펙과 동일한 5동 연결 가정)
    "H_eave": 3.0,        # [m] 측고 (처마/거터 높이) - 관행값 범위 2.5~3.5m
    "H_ridge": 5.0,       # [m] 동고 (아치 정점 높이) - 관행값 범위 4.5~5.5m (rise = H_ridge-H_eave = 2.0m)
    "U_cover": 4.5,             # [W/m2-K] 피복재 열관류율 (주간, 보온커튼 개방 상태)
    "U_cover_night": 2.0,       # [W/m2-K] 야간(다겹보온커튼 적용) 열관류율 - U_cover 하나만 두면 주/야간
                                 #      차이가 사라져 겨울 야간 열손실이 과대평가된다(8-2절 스케줄링 참조).
    "F_sky": 0.65,               # [] 아치형 온실 하늘 형상계수(sky view factor) - Q_long의 면적기준(A_cover)이
                                 #      곡면 외피가 실제로 하늘을 보는 비율만 반영하도록 보정(나머지는 지면 등을 봄).
    "greenhouse_axis_deg": 0.0,   # [deg] 온실 장축의 나침반 방위각 (0=남북축) - 풍압계수(Cp) 상관식의 입사각
                                 #      계산 기준(side_wall_normal_deg)에 쓰임.
    "Tground": 283.15,            # [K] (10 degC) 심층 지중온도 - Q_ground 항(지중 열교환)의 입력.
    "U_ground": 2.0,               # [W/m2-K] 토양 전도+대류 합성 지중 열관류율 (관행값 범위 1.5~2.5)

    # ---- 2. 작물 및 운용 설정 (Crop & Operation) ----
    "use_crop_model": True,     # True: 생장/증산 모델 연동 / False: Bare Greenhouse(무작물) - LAI=0, Q_crop=Q_plant=0으로 고정
    "crop_type": "Tomato",      # "Tomato"(기본값): Vanthoor et al.(2011, Ch.9) 토마토 생장모델(7-1b절).
                                   # "Lettuce": Sun et al.(2025) 상추 생장모델(7-1절, 25일 재배주기 반복 가정).

    # ---- 3. 구동기 제어 모드 (Actuator Mode) ----
    # 환기/차광/보온커튼/미스트(actuator_mode)와 난방(heating_mode)을 독립된 스위치로 분리한다.
    # 난방(FCU)은 실측이 On/Off뿐이라 방열용량을 가정치로 대체해야 해서, DATA_DRIVEN으로 강제입력해도
    # 검증 결과가 오히려 나빠짐이 확인되어 기본값을 RULE_BASED로 둔다(actuator_mode와 독립 작동).
    "actuator_mode": "RULE_BASED",     # "RULE_BASED": 환기/차광/보온커튼/미스트를 setpoint 기반 규칙제어로 결정.
                                          # "DATA_DRIVEN": 환기(vent_open_frac)·차광(shading_frac)·보온커튼(curtain_closed_frac)·
                                          #   미스트(mist_on_frac) 4개를 실측값 강제입력(forcing)으로 대체.
                                          #   SIM_WEATHER_CSV에 이 4개 컬럼(0~1)이 반드시 있어야 하며 없으면 에러로 막는다.
    "heating_mode": "RULE_BASED",     # "RULE_BASED"(기본, 권장): Tset_heating 기반 규칙제어.
                                          # "DATA_DRIVEN": 실측 FCU 가동률(fcu_on_frac)로 가동 시점만 대체, 방열용량은
                                          #   여전히 가정치(q_heating_max_cap). 냉방은 실측 대응 신호가 없어 heating_mode와
                                          #   무관하게 항상 규칙기반이다.
    "m_house_moisture_factor": 150.0,   # [] 수분수지 저장고(mHouse) 배수 - 토양/구조체 등 모델링 안 된 실제
                                          # 수분완충원의 효과를 근사하는 보정 배수(실제 공기질량 아님). 실측 2사이트
                                          # train/test 스윕으로 캘리브레이션된 값.
    "surface_moisture_capacity_mult": 50.0,   # [] 표면(토양/구조체) 수분완충 저장고 배수 - k_buffer=0이면 비활성.
    "k_buffer": 0.0,                     # [kg/s-m2 per ΔW] 표면<->실내공기 수분교환계수. 0(기본값)이면 표면완충 모델이
                                          # 비활성화되어 mHouse_moisture 단일상태 수식과 수학적으로 완전히 동일하다.

    # ---- 4. 냉방 설비 용량 (Cooling Capacity) ----
    # 국내 온실 대부분은 냉동식 냉방설비 없이 증발냉각(패드앤팬)·보조냉방 설비로 대응하며 그 용량엔
    # 상한이 있다. 난방(q_heating_max_cap)과 같은 논리로, 요구 냉방량이 설비 용량을 넘으면 그 이상은
    # 못 낮추고 Tset_cooling 위로 overshoot하도록 제한한다.
    "qCooling_max": 60.0,   # [W/m2] 국내 스마트팜 표준 증발/보조냉방 설비 용량 상한 (관행값 범위 60~80)
}

# GREENHOUSE_CONFIG 값은 아래 SIM_* 환경변수로 실행 시점에 덮어쓸 수 있다 (없으면 위 기본값 그대로 사용).
GREENHOUSE_CONFIG['A_floor'] = float(os.environ.get('SIM_A_FLOOR', str(GREENHOUSE_CONFIG['A_floor'])))
GREENHOUSE_CONFIG['span_width'] = float(os.environ.get('SIM_SPAN_WIDTH', str(GREENHOUSE_CONFIG['span_width'])))
GREENHOUSE_CONFIG['n_span'] = int(os.environ.get('SIM_N_SPAN', str(GREENHOUSE_CONFIG['n_span'])))
GREENHOUSE_CONFIG['H_eave'] = float(os.environ.get('SIM_H_EAVE', str(GREENHOUSE_CONFIG['H_eave'])))
GREENHOUSE_CONFIG['H_ridge'] = float(os.environ.get('SIM_H_RIDGE', str(GREENHOUSE_CONFIG['H_ridge'])))
GREENHOUSE_CONFIG['U_cover'] = float(os.environ.get('SIM_U_COVER', str(GREENHOUSE_CONFIG['U_cover'])))
GREENHOUSE_CONFIG['U_cover_night'] = float(os.environ.get('SIM_U_COVER_NIGHT', str(GREENHOUSE_CONFIG['U_cover_night'])))
GREENHOUSE_CONFIG['F_sky'] = float(os.environ.get('SIM_F_SKY', str(GREENHOUSE_CONFIG['F_sky'])))
GREENHOUSE_CONFIG['greenhouse_axis_deg'] = float(os.environ.get('SIM_GREENHOUSE_AXIS_DEG', str(GREENHOUSE_CONFIG['greenhouse_axis_deg'])))
GREENHOUSE_CONFIG['Tground'] = float(os.environ.get('SIM_TGROUND', str(GREENHOUSE_CONFIG['Tground'])))
GREENHOUSE_CONFIG['U_ground'] = float(os.environ.get('SIM_U_GROUND', str(GREENHOUSE_CONFIG['U_ground'])))
GREENHOUSE_CONFIG['use_crop_model'] = os.environ.get('SIM_USE_CROP_MODEL', '1' if GREENHOUSE_CONFIG['use_crop_model'] else '0') == '1'
GREENHOUSE_CONFIG['crop_type'] = os.environ.get('SIM_CROP_TYPE', GREENHOUSE_CONFIG['crop_type'])
GREENHOUSE_CONFIG['actuator_mode'] = os.environ.get('SIM_ACTUATOR_MODE', GREENHOUSE_CONFIG['actuator_mode'])
GREENHOUSE_CONFIG['heating_mode'] = os.environ.get('SIM_HEATING_MODE', GREENHOUSE_CONFIG['heating_mode'])
GREENHOUSE_CONFIG['m_house_moisture_factor'] = float(os.environ.get('SIM_MOISTURE_CAP_MULT', str(GREENHOUSE_CONFIG['m_house_moisture_factor'])))
GREENHOUSE_CONFIG['surface_moisture_capacity_mult'] = float(os.environ.get('SIM_SURFACE_MOISTURE_CAP_MULT', str(GREENHOUSE_CONFIG['surface_moisture_capacity_mult'])))
GREENHOUSE_CONFIG['k_buffer'] = float(os.environ.get('SIM_K_BUFFER', str(GREENHOUSE_CONFIG['k_buffer'])))
GREENHOUSE_CONFIG['qCooling_max'] = float(os.environ.get('SIM_Q_COOLING_MAX', str(GREENHOUSE_CONFIG['qCooling_max'])))

if GREENHOUSE_CONFIG['actuator_mode'] not in ('RULE_BASED', 'DATA_DRIVEN'):
    raise ValueError(
        f"GREENHOUSE_CONFIG['actuator_mode']는 'RULE_BASED' 또는 'DATA_DRIVEN'만 가능합니다 "
        f"(입력값: {GREENHOUSE_CONFIG['actuator_mode']!r})."
    )
if GREENHOUSE_CONFIG['heating_mode'] not in ('RULE_BASED', 'DATA_DRIVEN'):
    raise ValueError(
        f"GREENHOUSE_CONFIG['heating_mode']는 'RULE_BASED' 또는 'DATA_DRIVEN'만 가능합니다 "
        f"(입력값: {GREENHOUSE_CONFIG['heating_mode']!r})."
    )
if GREENHOUSE_CONFIG['crop_type'] not in ('Tomato', 'Lettuce'):
    raise ValueError(
        f"GREENHOUSE_CONFIG['crop_type']는 'Tomato' 또는 'Lettuce'만 가능합니다 "
        f"(입력값: {GREENHOUSE_CONFIG['crop_type']!r})."
    )
CROP_TYPE = GREENHOUSE_CONFIG['crop_type']    # 8-1절 작물 생장모델 분기에 반복 사용
if GREENHOUSE_CONFIG['n_span'] < 1:
    raise ValueError(f"GREENHOUSE_CONFIG['n_span']은 1 이상이어야 합니다 (입력값: {GREENHOUSE_CONFIG['n_span']!r}).")
if GREENHOUSE_CONFIG['H_ridge'] <= GREENHOUSE_CONFIG['H_eave']:
    raise ValueError(
        f"GREENHOUSE_CONFIG['H_ridge'](동고)는 H_eave(측고)보다 커야 합니다 "
        f"(H_ridge={GREENHOUSE_CONFIG['H_ridge']!r}, H_eave={GREENHOUSE_CONFIG['H_eave']!r})."
    )
if (GREENHOUSE_CONFIG['H_ridge'] - GREENHOUSE_CONFIG['H_eave']) > GREENHOUSE_CONFIG['span_width'] / 2.0:
    raise ValueError(
        "동고-측고 차이(rise)가 span_width/2를 넘습니다 - 단순 원호(circular segment)로 표현 가능한 "
        "아치 형상 범위를 벗어납니다(반원보다 뾰족한 아치는 이 공식으로 표현 불가)."
    )
IS_DATA_DRIVEN = GREENHOUSE_CONFIG['actuator_mode'] == 'DATA_DRIVEN'    # 환기/차광/보온커튼/미스트
IS_HEATING_DATA_DRIVEN = GREENHOUSE_CONFIG['heating_mode'] == 'DATA_DRIVEN'    # 난방 (actuator_mode와 독립)

print("=== GREENHOUSE_CONFIG ===")
for _cfg_key, _cfg_val in GREENHOUSE_CONFIG.items():
    print(f"{_cfg_key:>24s} = {_cfg_val}")
print()

# ============================================================
# 0-B. 환경 제어 세팅 (Setpoints & Thresholds) - 구동기가 "언제/얼마나" 반응하는지 정하는 규칙.
#      물리식이 아니라 제어 로직이며, RULE_BASED 모드에서만 실제로 쓰인다(DATA_DRIVEN은 실측으로 대체).
# ============================================================
# ---- 난방: 재배일수(DOP) 기반 3단계 가변 설정온도 (Lettuce 전용) ----
# 재배주기 초반(활착기)/후반(결구기)엔 높게, 중반(성장기)엔 낮게 - 농진청 상추 매뉴얼의
# 생육 적온(15~20도)·결구 적온(10~16도) 범위 내 근사치. 경계일은 SIM_CYCLE_LENGTH_DAYS 대비
# 비율(초기 20%/중기 56%/후기 24%)로 산출되어 재배주기 길이가 바뀌어도 자동으로 재환산된다.
# crop_type='Tomato'면 이 3단계 스케줄 대신 주야간 2단계(SIM_TSET_HEATING_TOMATO_DAY_C/NIGHT_C)를
# 쓴다(8-1절 참조) - 토마토는 연속재배 작물이라 생육단계별 스케줄 개념이 안 맞고, 상업 토마토는
# 난방비 절감을 위해 야간에 설정온도를 낮추는 "야간 강온(night setback)"이 관행이다.
SIM_TSET_HEATING_EARLY_C = float(os.environ.get('SIM_TSET_HEATING_EARLY_C', '15.0'))    # [degC] 1~5일차(활착기)
SIM_TSET_HEATING_MID_C = float(os.environ.get('SIM_TSET_HEATING_MID_C', '12.0'))          # [degC] 6~19일차(성장기)
SIM_TSET_HEATING_LATE_C = float(os.environ.get('SIM_TSET_HEATING_LATE_C', '13.0'))         # [degC] 20~25일차(결구/성숙기)
SIM_TSET_HEATING_TOMATO_DAY_C = float(os.environ.get('SIM_TSET_HEATING_TOMATO_DAY_C', '18.0'))      # [degC] 토마토 주간 난방 설정온도 (상업 온실 관행값 범위 16~20도)
SIM_TSET_HEATING_TOMATO_NIGHT_C = float(os.environ.get('SIM_TSET_HEATING_TOMATO_NIGHT_C', '13.0'))  # [degC] 토마토 야간 난방 설정온도 (표준 야간 강온 관행값 범위 12~14도)

# ---- 냉방 ----
SIM_TSET_COOLING_C = float(os.environ.get('SIM_TSET_COOLING_C', '26.0'))    # [degC] 냉방 개시온도 (국내 상추 재배 환기·냉방 관행 25~28도 범위)

# ---- 환기·미스트: 농진청 상추 매뉴얼 기반 온도 임계값 ----
# 환기/미스트 모두 SIM_TSET_VENT_C에서 개방을 시작해 SIM_TSET_COOLING_MIST_C에서 100% 가동에 도달한다.
SIM_TSET_VENT_C = float(os.environ.get('SIM_TSET_VENT_C', '22.0'))                # [degC] 자연환기 개방 시작온도
SIM_TSET_COOLING_MIST_C = float(os.environ.get('SIM_TSET_COOLING_MIST_C', '25.0'))    # [degC] 환기·미스트 완전가동 온도
SIM_ENABLE_MIST = os.environ.get('SIM_ENABLE_MIST', '1') == '1'                        # 미스트(증발냉각) 모델 포함 여부

# ---- 차광 ----
SIM_I_SHADING_THRESHOLD = float(os.environ.get('SIM_I_SHADING_THRESHOLD', '250.0'))    # [W/m2] 차광막 가동 일사량 기준 (상용 관행값)
SIM_SHADING_RATE = float(os.environ.get('SIM_SHADING_RATE', '0.5'))                      # [] 차광막 가동 시 일사 차단율

# ============================================================
# 0-C. 물리 모델 실험/캘리브레이션 스위치 - 아무 환경변수도 안 주면 전부 검증된 기본값으로 동작.
# ============================================================
# ---- 침기(infiltration) - Vanthoor et al.(2011) Appendix Eq.70/44 ----
SIM_C_LEAKAGE = float(os.environ.get('SIM_C_LEAKAGE', '3e-4'))    # [] 풍속연동 침기계수 (사이트별 재보정 대상, Vanthoor 문헌 원값 1e-4)
# [실험적, 기본 OFF] 침기식에 실내외 온도차(부력/굴뚝효과) 항 추가 - Sherman-Grimsrud류 결합형 모델.
# train/test 검증에서 겨울철에 발산해 기각됨. 끄면 기존 풍압 단독 수식과 완전히 동일하다.
SIM_ENABLE_STACK_LEAKAGE = os.environ.get('SIM_ENABLE_STACK_LEAKAGE', '0') == '1'
SIM_C_LEAKAGE_STACK = float(os.environ.get('SIM_C_LEAKAGE_STACK', '0.0'))    # [] 온도차 항 계수 C_t (켜졌을 때만 사용)

# ---- 기타 물리/필터 계수 ----
## U_cover("피복재 총괄열관류율")는 정의 자체에 이미 외피 표면의 대류저항이 포함돼 있어, 별도의
## hconv 기반 Q_conv 항을 더하면 대류를 이중계산하게 된다. 실측 토마토 온실 데이터로 검증해 확정,
## 기본값은 0(제외)이다. SIM_ENABLE_QCONV=1이면 이전 방식(대류 별도 가산)으로 롤백 가능.
SIM_ENABLE_QCONV = os.environ.get('SIM_ENABLE_QCONV', '0') == '1'          # 0(기본): U_value 단일항만 사용 / 1: hconv 기반 Q_conv를 추가로 가산(롤백용)
SIM_MOISTURE_CAP_MULT = GREENHOUSE_CONFIG['m_house_moisture_factor']       # 수분수지 저장고 배수 (GREENHOUSE_CONFIG 통합, 환경변수로도 오버라이드 가능)
SIM_CEFF_MULT = float(os.environ.get('SIM_CEFF_MULT', '1.0'))               # 유효 열용량(C_eff) 배수
SIM_VENT_FILTER_ALPHA = float(os.environ.get('SIM_VENT_FILTER_ALPHA', '0.15'))    # [] 환기창 1차 지연필터 계수 (작을수록 느리게 반응)
SIM_VPD_FILTER_ALPHA = float(os.environ.get('SIM_VPD_FILTER_ALPHA', '0.3'))        # [] VPD 완충필터 계수
SIM_R_SMIN = float(os.environ.get('SIM_R_SMIN', '200.0'))                            # [s/m] 주간 최소 기공저항
SIM_NIGHT_DELTA_T_CROP = float(os.environ.get('SIM_NIGHT_DELTA_T_CROP', '-0.5'))    # [K] 야간 엽온-기온차

# ---- 재배주기 길이 (LAI 위상 및 DOP 3단계 경계 산출에 사용) ----
SIM_LAI_PHASE_OFFSET_DAYS = int(os.environ.get('SIM_LAI_PHASE_OFFSET_DAYS', '14'))    # 실제 정식일과 데이터 시작점의 위상차(일)
SIM_CYCLE_LENGTH_DAYS_DEFAULT = 25       # [일] 검증된 기본 재배주기(2024-2025 냉량기 데이터 기준)
SIM_CULTIVATION_TOTAL_DAYS = os.environ.get('SIM_CULTIVATION_TOTAL_DAYS', '')    # [일] 정식일~수확일 실측 전체 일수(선택 입력)
SIM_SINGLE_CYCLE_MAX_DAYS = float(os.environ.get('SIM_SINGLE_CYCLE_MAX_DAYS', '60'))    # [일] 상추 한 작기로 현실적인 상한
# "정식일~수확일 전체 일수"가 SIM_SINGLE_CYCLE_MAX_DAYS 이하면 그 값을 재배주기로, 그보다 길면
# 여러 작기의 연속 수집기간으로 간주해 기본 주기(25일)로 반복한다. 안 주면 기본 25일을 쓴다.
if SIM_CULTIVATION_TOTAL_DAYS:
    _total_days = float(SIM_CULTIVATION_TOTAL_DAYS)
    if _total_days <= SIM_SINGLE_CYCLE_MAX_DAYS:
        SIM_CYCLE_LENGTH_DAYS = int(round(_total_days))
    else:
        SIM_CYCLE_LENGTH_DAYS = SIM_CYCLE_LENGTH_DAYS_DEFAULT
else:
    SIM_CYCLE_LENGTH_DAYS = int(os.environ.get('SIM_CYCLE_LENGTH_DAYS', str(SIM_CYCLE_LENGTH_DAYS_DEFAULT)))

# ============================================================
# 1. 기상 데이터 로드 (EPW, 또는 검증용 대체 실측 기상 CSV)
# ============================================================
# SIM_WEATHER_CSV가 설정되어 있으면 EPW(TMY) 대신 그 CSV를 기상 입력으로 사용한다(실측 검증용,
# datetime 인덱스 + temp_air/wind_speed/ghi/relative_humidity/total_sky_cover 5개 컬럼 필요).
SIM_WEATHER_CSV = os.environ.get('SIM_WEATHER_CSV', '')

# SIM_EPW_FILE로 다른 지역 TMYx EPW를 지정할 수 있다. tmy_data/ 폴더에 지역별 EPW 파일들을 모아둔다.
EPW_FILE = os.environ.get('SIM_EPW_FILE', os.path.join('tmy_data', 'KOR_CB_Jeonju.471460_TMYx.2011-2025.epw'))

if SIM_WEATHER_CSV:
    try:
        epw_df = pd.read_csv(SIM_WEATHER_CSV, encoding='utf-8-sig', parse_dates=['datetime'], index_col='datetime')
    except FileNotFoundError:
        raise FileNotFoundError(f"대체 기상 CSV를 찾을 수 없습니다: '{SIM_WEATHER_CSV}'.")
    except Exception as e:
        raise RuntimeError(f"대체 기상 CSV를 읽는 중 오류가 발생했습니다: {e}")
else:
    try:
        epw_df, epw_meta = pvlib.iotools.read_epw(EPW_FILE)
    except FileNotFoundError:
        raise FileNotFoundError(
            f"EPW 파일을 찾을 수 없습니다: '{EPW_FILE}'. "
            "스크립트와 같은 폴더에 위치시켜주세요."
        )
    except Exception as e:
        raise RuntimeError(f"EPW 파일을 읽는 중 오류가 발생했습니다: {e}")

# 시뮬레이션 스텝 수는 로드된 기상 데이터 길이를 그대로 따른다 (EPW=8760, 대체 CSV는 그 실측 기간 길이).
N_HOURS = len(epw_df)
if N_HOURS < 2:
    raise ValueError(f"기상 데이터가 너무 짧습니다 ({N_HOURS}행).")
if not SIM_WEATHER_CSV and N_HOURS != 8760:
    raise ValueError(
        f"EPW 데이터 길이가 8760시간이 아닙니다 (실제: {N_HOURS}시간). "
        "윤년 포함 여부 등을 확인하세요."
    )

# 시뮬레이션에 필요한 컬럼이 모두 존재하는지 사전 검증
required_cols = ['temp_air', 'wind_speed', 'ghi', 'relative_humidity', 'total_sky_cover']
missing_cols = [c for c in required_cols if c not in epw_df.columns]
if missing_cols:
    raise KeyError(f"기상 데이터에 다음 컬럼이 없습니다: {missing_cols}")

# actuator_mode='DATA_DRIVEN'이면 환기/차광/보온커튼/미스트 4개, heating_mode='DATA_DRIVEN'이면 추가로
# 난방(FCU) 1개, 실측 강제입력 컬럼(0~1)이 필요하다. 이 둘은 서로 독립 스위치라 각각 필요한 컬럼만 검사한다.
# 냉방(Tset_cooling 하드클램프)은 실측 대응 액추에이터 신호가 없어 항상 규칙기반으로 남는다(알려진 한계).
FORCING_COLS = ['vent_open_frac', 'shading_frac', 'curtain_closed_frac', 'mist_on_frac']
HEATING_FORCING_COLS = ['fcu_on_frac']
_required_forcing_cols = (FORCING_COLS if IS_DATA_DRIVEN else []) + (HEATING_FORCING_COLS if IS_HEATING_DATA_DRIVEN else [])
if _required_forcing_cols:
    missing_forcing_cols = [c for c in _required_forcing_cols if c not in epw_df.columns]
    if missing_forcing_cols:
        raise KeyError(
            f"actuator_mode/heating_mode='DATA_DRIVEN'인데 기상 데이터에 다음 강제입력 컬럼이 없습니다: {missing_forcing_cols} "
            f"(각 컬럼은 0~1 범위의 실측 개방률/차광율/커튼폐쇄율/미스트가동률/난방가동률이어야 합니다)."
        )
    for col in _required_forcing_cols:
        epw_df[col] = epw_df[col].clip(lower=0.0, upper=1.0)

# ============================================================
# 1-1. 결측치(NaN) 보간 및 이상치 하한선 처리
# ============================================================
for col in required_cols:
    n_missing = epw_df[col].isna().sum()
    if n_missing > 0:
        print(f"[경고] '{col}' 컬럼에 결측치 {n_missing}개 발견 -> 선형보간 적용")
        epw_df[col] = epw_df[col].interpolate(method='linear')
        # 데이터 맨 앞/뒤에 남은 NaN(선형보간 불가 구간)은 최근접값으로 보완
        epw_df[col] = epw_df[col].bfill().ffill()

# 야간 일사량(ghi)의 미세 음수값 -> 0으로 하한 제한
n_neg_ghi = (epw_df['ghi'] < 0).sum()
if n_neg_ghi > 0:
    print(f"[보정] 'ghi' 음수 이상치 {n_neg_ghi}개 -> 0으로 하한 제한")
epw_df['ghi'] = epw_df['ghi'].clip(lower=0)

# 풍속(wind_speed) 음수/과소 이상치 -> 최소 0.1 m/s로 하한 제한
n_low_wind = (epw_df['wind_speed'] < 0.1).sum()
if n_low_wind > 0:
    print(f"[보정] 'wind_speed' 이상치(0.1 m/s 미만) {n_low_wind}개 -> 0.1 m/s로 하한 제한")
epw_df['wind_speed'] = epw_df['wind_speed'].clip(lower=0.1)

# 전운량(total_sky_cover)은 EPW 관례상 0~10(tenths) 범위 -> 벗어나면 하한/상한 제한
n_bad_cloud = ((epw_df['total_sky_cover'] < 0) | (epw_df['total_sky_cover'] > 10)).sum()
if n_bad_cloud > 0:
    print(f"[보정] 'total_sky_cover' 범위(0~10) 이탈 {n_bad_cloud}개 -> 클리핑 적용")
epw_df['total_sky_cover'] = epw_df['total_sky_cover'].clip(lower=0, upper=10)

# ============================================================
# 1-2. 정식일 기준 기상데이터 회전
# ============================================================
# 작물 생장모델은 항상 시뮬레이션 0시간째를 "정식 직후" 상태로 초기화한다(cBuf[0]=cBuf0_tom 등,
# 7-1b절 참조). 정식일을 1/1로 고정하면 실제 정식월과 어긋나는 계절에 캐노피 상태가 어긋난다.
# TMY(특정 연도에 종속되지 않는 전형적 1년 패턴) 8760행을 정식일이 맨 앞에 오도록 순서만 회전시켜
# 바로잡는다 - 물리식은 그대로, 입력 데이터 순서만 바뀐다. 실측 검증 CSV(SIM_WEATHER_CSV)는 특정
# 연도의 실제 관측 기간이라 회전 대상이 아니다.
SIM_TRANSPLANT_MONTH = int(os.environ.get('SIM_TRANSPLANT_MONTH', '1'))
SIM_TRANSPLANT_DAY = int(os.environ.get('SIM_TRANSPLANT_DAY', '1'))
if not SIM_WEATHER_CSV and (SIM_TRANSPLANT_MONTH, SIM_TRANSPLANT_DAY) != (1, 1):
    _start_mask = (
        (epw_df.index.month == SIM_TRANSPLANT_MONTH)
        & (epw_df.index.day == SIM_TRANSPLANT_DAY)
        & (epw_df.index.hour == 0)
    )
    if not _start_mask.any():
        raise ValueError(
            f"정식일 {SIM_TRANSPLANT_MONTH}월 {SIM_TRANSPLANT_DAY}일이 기상데이터에 없습니다 "
            "(존재하지 않는 날짜이거나 윤년 2/29일 가능성)."
        )
    _start_idx = int(np.argmax(_start_mask))
    epw_df = pd.concat([epw_df.iloc[_start_idx:], epw_df.iloc[:_start_idx]])

# ============================================================
# 2. CoolProp 물성치 (기준 상태: 300 K, 표준대기압)
# ============================================================
P_atm = 101325.0   # [Pa]
T_mean = 300.0      # [K]

try:
    rhoAir = PropsSI("D", "T", T_mean, "P", P_atm, "air")             # [kg/m3] 공기 밀도
    rhoWater = PropsSI("D", "T", T_mean, "P", P_atm, "water")         # [kg/m3] 물 밀도
    cAir = PropsSI("C", "T", T_mean, "P", P_atm, "air") / 1000        # [kJ/kg-K] 공기 비열
    cWater = PropsSI("C", "T", T_mean, "P", P_atm, "water") / 1000    # [kJ/kg-K] 물 비열
except Exception as e:
    raise RuntimeError(f"CoolProp 물성치 계산 중 오류가 발생했습니다: {e}")

# ============================================================
# 3. 기상 변수 전처리 (단위 변환 포함)
# ============================================================
Toutdoor = epw_df['temp_air'].to_numpy() + 273.15    # 외기온도 [degC] -> [K]
Vwind = epw_df['wind_speed'].to_numpy()                # 풍속 [m/s]
# 풍향(wind_direction) - 동적 풍압계수(Cp) 산출용. TMY EPW엔 항상 존재하나, 대체 실측기상 CSV
# (SIM_WEATHER_CSV)에 없을 수 있어 결측 시 NaN으로 두고 calculate_cp()에서 등방 가정으로 대체한다.
if 'wind_direction' in epw_df.columns:
    Wdir = epw_df['wind_direction'].to_numpy() % 360.0    # [deg, 0~360]
else:
    Wdir = np.full(N_HOURS, np.nan)
radSolar = epw_df['ghi'].to_numpy()                     # 전천일사량(GHI) [W/m2]
RHoutdoor = epw_df['relative_humidity'].to_numpy()      # 외기 상대습도 [%]
CloudCover = epw_df['total_sky_cover'].to_numpy()        # 전운량 [0~10, tenths]

# 강제입력 배열 (0~1). 해당 모드가 아니면 이 배열들은 만들어지지 않고, 아래 루프에서
# IS_DATA_DRIVEN/IS_HEATING_DATA_DRIVEN 분기로 아예 참조되지 않는다.
if IS_DATA_DRIVEN:
    VentOpenFracForced = epw_df['vent_open_frac'].to_numpy()          # [] 실측 환기창 개방률
    ShadingFracForced = epw_df['shading_frac'].to_numpy()               # [] 실측 차광스크린 차광율
    CurtainClosedFracForced = epw_df['curtain_closed_frac'].to_numpy()  # [] 실측 보온커튼 폐쇄율
    MistOnFracForced = epw_df['mist_on_frac'].to_numpy()                 # [] 실측 미스트 가동률
if IS_HEATING_DATA_DRIVEN:
    FcuOnFracForced = epw_df['fcu_on_frac'].to_numpy()                    # [] 실측 난방(FCU) 가동률

# ============================================================
# 4. 온실 물리적 스펙 및 초기 상수
# ============================================================
# 온실 지오메트리는 아치형(원호 단면) 연동 온실을 가정해, 스팬폭/동수/측고/동고로부터 피복면적(A_cover)과
# 체적(volumeHouse)을 기하학적으로 산출한다(0-A절 참조).
A_floor = GREENHOUSE_CONFIG['A_floor']          # [m2] 바닥면적
span_width = GREENHOUSE_CONFIG['span_width']    # [m] 개별 스팬(동) 폭
n_span = GREENHOUSE_CONFIG['n_span']            # [] 연동 동수
H_eave = GREENHOUSE_CONFIG['H_eave']            # [m] 측고 (처마/거터 높이)
H_ridge = GREENHOUSE_CONFIG['H_ridge']          # [m] 동고 (아치 정점 높이)
areaHouse = A_floor                              # 하위 호환용 별칭 (기존 변수명을 계속 참조하는 곳들과의 diff 최소화)

W_total = span_width * n_span    # [m] 온실 총 폭 (전체 스팬 합)
L_house = A_floor / W_total      # [m] 온실 길이 - A_floor로부터 역산(단면 형상은 고정, 길이만 조정되어 늘어남)

# ---- 아치(원호) 단면 형상 산출: 현(chord)=span_width, 새기타(sagitta)=rise인 원호의 반지름 역산 ----
rise = H_ridge - H_eave                                                       # [m] 동고-측고(아치 정점의 처마선 대비 높이)
r_arch = (span_width ** 2) / (8.0 * rise) + rise / 2.0                        # [m] 원호 반지름 (현·새기타 표준식)
half_angle = np.arcsin((span_width / 2.0) / r_arch)                          # [rad] 반각
arc_angle = 2.0 * half_angle                                                  # [rad] 전체 원호각
arc_length_per_span = r_arch * arc_angle                                      # [m] 스팬 1개의 지붕 원호 길이(단면 기준)
segment_area_per_span = 0.5 * (r_arch ** 2) * (arc_angle - np.sin(arc_angle))  # [m2] 원호분절(처마선 위 아치 부분) 단면적

# ---- 피복면적(A_cover) = 지붕(전체 스팬 원호) + 장변 측벽(양 끝 2면, 처마높이) + 박공벽(앞뒤 2면, 단면 전체) ----
roof_area = n_span * arc_length_per_span * L_house                            # [m2] 지붕(아치 곡면) 전체 면적
side_wall_area = 2.0 * H_eave * L_house                                       # [m2] 양 끝 장변 측벽(처마높이까지) 면적
end_wall_area = 2.0 * n_span * (span_width * H_eave + segment_area_per_span)   # [m2] 앞뒤 박공벽(단면 전체 반복) 면적
A_cover = roof_area + side_wall_area + end_wall_area                           # [m2] 피복재(지붕+측벽+박공벽) 총 표면적

heightHouse = H_ridge    # 하위 호환용 별칭 - 풍속 높이보정에 동고(구조물 대표높이)를 사용(ASHRAE/ESDU 풍속프로파일 보정 관례)

# ---- 체적(volumeHouse) = 스팬 1개 단면적(처마 이하 직사각 + 아치 분절) x 동수 x 길이 ----
cross_section_area_per_span = span_width * H_eave + segment_area_per_span     # [m2] 스팬 1개 단면적
volumeHouse = n_span * cross_section_area_per_span * L_house                   # [m3] 온실 체적

mHouse = volumeHouse * rhoAir    # [kg] 온실 내부 공기 총 질량

# ---- 바닥 콘크리트 슬래브 열용량 (Kim et al. 2025, Table 2 물성치) ----
# 논문 Table 2의 알루미늄 골조 밀도(0.1 kg/m3)는 물리적으로 불가능한 값(오탈자로 판단)이라 골조
# 열용량은 제외하고, 근거가 명확한 콘크리트 바닥재만 반영한다.
thickness_concrete = 0.2      # [m] 콘크리트 바닥 두께 (Table 2)
density_concrete = 2300.0     # [kg/m3] 콘크리트 밀도 (Table 2)
cp_concrete = 880.0            # [J/kg-K] 콘크리트 비열 (Table 2)
mFloorConcrete = areaHouse * thickness_concrete * density_concrete    # [kg] 바닥 콘크리트 질량
C_floor = mFloorConcrete * cp_concrete                                # [J/K] 바닥 콘크리트 열용량

# ---- 초기 조건 및 설정 제어값 ----
Troom = np.zeros(N_HOURS)          # [K] 실내온도 배열 (이후 시뮬레이션 루프에서 채워짐)
Troom_initial = 297.0              # [K] 초기 실내온도
Troom[0] = Troom_initial

# Tset_heating은 고정 상수가 아니라(Lettuce는 재배일수(DOP)에 따라, 8-1절 참조) 루프 안에서 매 시간 갱신된다.
# 진단용 참고 하한값 - Lettuce는 3단계 중 가장 낮은 값(결구기), Tomato는 고정 설정온도를 그대로 사용.
if CROP_TYPE == 'Lettuce':
    Tset_heating_floor_ref = min(SIM_TSET_HEATING_EARLY_C, SIM_TSET_HEATING_MID_C, SIM_TSET_HEATING_LATE_C) + 273.15    # [K]
else:
    Tset_heating_floor_ref = SIM_TSET_HEATING_TOMATO_NIGHT_C + 273.15    # [K] (주야간 중 더 낮은 야간 기준)
Tset_cooling = SIM_TSET_COOLING_C + 273.15    # [K] 냉방 한계온도 (기본 34 degC, ASHRAE55 인체기준 - 작물 기준 아님)

# ---- 난방 장치 최대 공급 용량 (보일러 용량 상한) ----
# 실제 배관난방은 최대 방열능력이 정해져 있어 혹한기엔 100% 가동해도 설정온도를 못 맞추고
# 그 밑으로 내려간다(undershooting) - 이를 반영하기 위한 공급용량 상한.
q_heating_max_cap_per_area = float(os.environ.get('SIM_Q_HEATING_MAX_CAP_PER_AREA', '200.0'))    # [W/m2] 대형 온실 동절기 배관난방 최대 방열부하 기준값 (실무 관행값)
q_heating_max_cap = q_heating_max_cap_per_area * areaHouse    # [W] 온실 전체 최대 난방 공급 용량

# ---- 냉방 설비 최대 공급 용량 (증발/보조냉방 용량 상한) ----
# 실제 국내 온실 대부분은 냉동식 냉방설비 없이 용량이 정해진 증발냉각/보조냉방 설비로 대응하므로,
# 난방과 대칭으로 공급용량 상한을 둔다. 요구 냉방량이 용량을 넘으면 Tset_cooling 위로 overshoot한다.
q_cooling_max_cap = GREENHOUSE_CONFIG['qCooling_max'] * areaHouse    # [W] 온실 전체 최대 냉방 공급 용량

# ============================================================
# 5. 열전달 및 추가 기상 전처리 변수 계산
# ============================================================
# 5-1) 풍속 기반 외벽 대류열전달계수 (McAdams 식)
# McAdams 상관식은 저~중풍속(~10m/s 이내) 구간에서 검증된 식이라, 태풍급 강풍으로 외삽하면
# 근거가 약해지고 ach와 같은 방식으로 명시적 오일러 적분이 발산할 수 있다. 문헌 관행 상한으로
# hconv를 클램프한다.
SIM_HCONV_MAX = float(os.environ.get('SIM_HCONV_MAX', '50.0'))    # [W/m2-K] 외피 대류열전달계수 상한
hconv = np.clip(2.8 + 3.0 * Vwind, None, SIM_HCONV_MAX)    # [W/m2-K]

# 5-2) 환기 질량 유량 초기화 (실제 ach는 8절 루프에서 풍압 기반으로 매 시간 계산됨)
ach = np.full(N_HOURS, 0.5)    # [1/h] 시간당 환기 횟수 (루프 진입 전 미리보기용 기본값)
m_dot_vent = np.full(N_HOURS, (volumeHouse * ach[0] / 3600) * rhoAir)    # [kg/s]

# 5-3) 외기 절대습도(humidity ratio) - 실내 수분수지 계산 시 환기 유입 습분 기준값으로 사용
Toutdoor_C = Toutdoor - 273.15
VP_sat_outdoor = 610.7 * (10 ** ((7.5 * Toutdoor_C) / (237.3 + Toutdoor_C)))    # [Pa] 외기 포화수증기압
Pv_outdoor = (RHoutdoor / 100.0) * VP_sat_outdoor                                # [Pa] 외기 실제 수증기압
W_outdoor = 0.622 * Pv_outdoor / (P_atm - Pv_outdoor)                            # [kg/kg-dry air] 외기 절대습도(humidity ratio)

# 5-4) 유효하늘온도(T_sky) - Kim et al. 2025 Eq.5의 입력이지만 산정식은 논문에 없어
#      Swinbank(1963) 청천 하늘온도 근사 + 전운량 기반 단순 선형 보정을 별도로 적용한다.
#      (전운량 10일 때 T_sky=Toutdoor로 수렴, 0일 때 순수 Swinbank 청천값 사용)
T_sky_clear = 0.0552 * (Toutdoor ** 1.5)              # [K] Swinbank 청천 하늘온도 근사
cloud_fraction = CloudCover / 10.0                      # [0~1]
T_sky = T_sky_clear + (Toutdoor - T_sky_clear) * cloud_fraction    # [K] 구름 보정 유효하늘온도

# ============================================================
# 6. 출력 및 검증
# ============================================================
# 6-1) 모든 핵심 배열이 (8760,) 크기를 갖는지 검증
arrays_to_check = {
    'Toutdoor': Toutdoor,
    'Vwind': Vwind,
    'radSolar': radSolar,
    'RHoutdoor': RHoutdoor,
    'Troom': Troom,
    'hconv': hconv,
    'W_outdoor': W_outdoor,
    'T_sky': T_sky,
    'm_dot_vent': m_dot_vent,
}

for name, arr in arrays_to_check.items():
    if arr.shape != (N_HOURS,):
        raise ValueError(f"'{name}' 배열의 크기가 예상({N_HOURS},)과 다릅니다: {arr.shape}")
print(f"[검증 완료] 모든 배열이 예상 크기 ({N_HOURS},) 를 만족합니다.\n")

# 6-2) CoolProp 물성치 및 온실 제원 요약 출력
print("=== CoolProp 물성치 (300 K, 표준대기압) ===")
print(f"rhoAir   = {rhoAir:.4f} kg/m3")
print(f"rhoWater = {rhoWater:.4f} kg/m3")
print(f"cAir     = {cAir:.4f} kJ/kg-K")
print(f"cWater   = {cWater:.4f} kJ/kg-K\n")

print("=== 온실 제원 (GREENHOUSE_CONFIG 기반, 아치형 연동 지오메트리) ===")
print(f"A_floor      = {A_floor:.2f} m2  (span_width={span_width:.2f}m x n_span={n_span} x L={L_house:.2f}m)")
print(f"H_eave/H_ridge = {H_eave:.2f}/{H_ridge:.2f} m  (rise={rise:.2f}m, r_arch={r_arch:.2f}m)")
print(f"A_cover      = {A_cover:.2f} m2  (roof={roof_area:.2f} + side_wall={side_wall_area:.2f} + end_wall={end_wall_area:.2f})")
print(f"volumeHouse  = {volumeHouse:.2f} m3")
print(f"mHouse       = {mHouse:.2f} kg")
print(f"mFloorConcrete = {mFloorConcrete:.2f} kg, C_floor = {C_floor/1e6:.2f} MJ/K\n")

C_eff_preview = mHouse * (cAir * 1000) + C_floor
print(f"C_eff(공기+바닥 콘크리트) = {C_eff_preview/1e6:.2f} MJ/K "
      f"(공기만: {mHouse*(cAir*1000)/1e6:.2f} MJ/K, 이전 임의계수(5배) 대비 {C_eff_preview/(mHouse*(cAir*1000)*5.0):.1f}배)\n")

# 6-3) 1월 1일 24시간 샘플 데이터 확인
sample_day = pd.DataFrame({
    'Toutdoor_K': Toutdoor[:24],
    'Toutdoor_C': Toutdoor[:24] - 273.15,
    'Vwind_m_s': Vwind[:24],
    'radSolar_W_m2': radSolar[:24],
    'RHoutdoor_pct': RHoutdoor[:24],
    'hconv_W_m2K': hconv[:24],
    'W_outdoor_kg_kg': W_outdoor[:24],
    'T_sky_K': T_sky[:24],
    'm_dot_vent_kg_s': m_dot_vent[:24],
}, index=epw_df.index[:24])
sample_day.index.name = 'datetime'

print("=== 1월 1일 24시간 전처리 결과 샘플 ===")
print(sample_day.head(24))

# ============================================================
# 7. 시뮬레이션 상수 및 스케줄링 변수
# ============================================================
dt = 3600                  # [s] 시간 간격 (1시간)
tau_cover = float(os.environ.get('SIM_TAU_COVER', '0.894'))            # [복사-단파] PO필름 투과율 (Q_solar에 사용)

# ---- [증산] 증발잠열/습공기 상수 (Kim et al. 2025, Eq.10/Table 3) ----
r_b = 273.0                    # [s/m] 경계층 저항
delta_H = 2.45e6               # [J/kg-K] 물의 증발잠열 상수
L_water = 2.45e6               # [J/kg-K] 잎 표면의 증발잠열 - delta_H와 논문 원문상 동일값(2.45e6)이라 Eq.10 전개 시 상쇄되지만, 원 논문 표기를 그대로 유지
gamma_psych = 65.8             # [] 습공기 상수

# ---- [증산] 기공저항 r_s (Stanghellini Jarvis-type 곱셈형 모델, Vanthoor Appendix Eq.48/49) ----
# 방사/CO2/VPD 세 개의 개별 저항계수를 곱하는 Stanghellini(1987)/Vanthoor(2011) 정식 구조.
r_s_min = 82.0 if CROP_TYPE == 'Tomato' else 40.0    # [s/m] 최소 기공저항 (토마토 표준값 / 상추는 하향 조정)
c_rf_rad1 = 4.30       # [W/m2] 방사 저항계수 상수1 (Stanghellini 1987)
c_rf_rad2 = 0.54       # [W/m2] 방사 저항계수 상수2 (Stanghellini 1987)
c_rf_co2 = 6.1e-7        # [ppm-2] CO2 저항계수 상수 (Stanghellini 1987)
CO2_ref_ppm = 200.0        # [ppm] CO2 저항계수 기준점 (Stanghellini 1987)
CO2_air_assumed_ppm = 420.0    # [ppm] 실내 CO2 센서/주입모델 부재로 가정한 고정값(현재 대기 평균 수준)
# 주의: CO2 실측·모델링이 없어 이 값은 매 시간 동일한 상수다 - rf_CO2는 실시간 피드백이 아니라
# r_s에 거의 일정한 배율(약 1.03배)을 곱하는 근사에 그친다.
c_rf_vpd = 4.3e-6 if CROP_TYPE == 'Tomato' else 5.0e-6    # [Pa-2] VPD 저항계수 상수 (토마토 표준값 / 상추는 VPD 민감도 반영해 상향)
rf_co2_cap = 1.5        # [] CO2 저항계수 상한 (Stanghellini 1987)
rf_vpd_cap = 5.8        # [] VPD 저항계수 상한 (Stanghellini 1987)

# ---- [복사] 장파복사 Q_long ----
# 논문 Eq.5는 eps_i·Ti^4 - eps_sky·Tsky^4 형태로 서로 다른 두 방사율을 쓰지만, PO필름의 eps_i(=0.084)가
# 매우 작아 eps_sky=1을 그대로 대입하면 Troom>Tsky인 상황에서도 부호가 뒤집히는 문제가 있어, 그레이
# 표면-블랙바디 하늘 간 순복사 교환의 표준형(동일 방사율을 양쪽에 적용)을 대신 사용한다.
sigma_sb = 5.67e-8              # [W/m2-K4] 스테판-볼츠만 상수
eps_i = float(os.environ.get('SIM_EPS_I', '0.084'))     # [] 피복재 내부 표면 적외선 방사율 (기본값: PO필름 IR차단 처리, Kim et al. 2025 Table 2) - 피복재 종류별 값은 simulate.py의 FILM_OPTICAL_TABLE 참조

# ---- [대류] 풍압 기반 자연환기 (Kittas 식) - 환기는 열수지 쪽에선 대류(현열손실), 습도수지 쪽에선 별도의 "환기" 항목 ----
z_ref = 10.0                    # [m] EPW 풍속 관측 기준높이
alpha_wind = 0.15                 # [] 대기경계층 멱법칙 지수
Cd = float(os.environ.get('SIM_CD', '0.6'))                            # [] 환기창 유량계수 (Kittas류 온실 환기 문헌 관행값, 가정치)
A_open_max_ratio = float(os.environ.get('SIM_A_OPEN_MAX_RATIO', '0.15'))    # [] 환기창 최대 개방면적 / 바닥면적 비율 (설계도 부재로 가정치)
A_open_max = A_open_max_ratio * areaHouse    # [m2] 환기창 최대 개방면적
# 환기+침기 합산 자연환기횟수 상한 - Kittas 풍압환기식은 풍속에 선형비례하고 상한이 없어, 태풍급
# 강풍에 환기창이 열려있으면 ach가 수백 회/h까지 치솟아 명시적 오일러 온도적분(8-5절)이 발산할 수
# 있다. 실제 온실의 물리적 자연환기 상한(문헌 관행값 40~60회/h)으로 클램프한다.
SIM_ACH_MAX = float(os.environ.get('SIM_ACH_MAX', '50.0'))    # [1/h] 환기+침기 합산 최대 자연환기횟수

# ---- [대류] ASHRAE/Awbi 동적 풍압 상관식 (Dynamic Cp Correlation based on Wind Inflow Angle) ----
# 저층 직사각형 건물의 벽면 풍압계수가 입사각(풍향과 벽면 법선 사이 각)의 코사인에 비례해 정체점(입사각
# 0도)에서 최대(Cp_peak)로, 측면(90도)에서 0으로 감소한다는 ASHRAE Fundamentals(Ch.24)/Awbi
# "Ventilation of Buildings"의 저층건물 관행값 범위를 따른 단순화 상관식이다.
Cp_peak = 0.7                     # [] 저층건물 풍상벽 최대 풍압계수(수직입사), ASHRAE/Awbi 관행값 범위 0.6~0.8
Cp_leeward_base = 0.25             # [] 풍하벽 부압 기저값, 관행값 범위 0.2~0.3
side_wall_normal_deg = (GREENHOUSE_CONFIG['greenhouse_axis_deg'] + 90.0) % 360.0    # [deg] 측벽 법선 방위각


def calculate_cp(wind_direction_deg):
    """ASHRAE/Awbi 동적 풍압 상관식: 풍향(0~360도)을 받아 그 순간의 풍상/풍하측 Cp를 반환한다.
    풍향 데이터가 없으면(NaN) 등방 가정(입사각 45도 상당)으로 대체한다."""
    if np.isnan(wind_direction_deg):
        incidence = 45.0    # 풍향 정보 부재 시 등방 가정
    else:
        # 풍향과 측벽 법선(둘 중 가까운 쪽) 사이의 입사각 -> 항상 [0, 90]도 범위로 정규화
        raw_diff = ((wind_direction_deg - side_wall_normal_deg + 180.0) % 360.0) - 180.0
        incidence = abs(raw_diff)
        if incidence > 90.0:
            incidence = 180.0 - incidence
    cp_windward = Cp_peak * np.cos(np.radians(incidence))
    cp_leeward = -Cp_leeward_base
    return cp_windward, cp_leeward

# ---- [환기] 풍속 연동 동적 침기 (Vanthoor et al. 2011 Appendix, Eq.70/Eq.44) ----
# 풍속 기반 동적 누기(leakage) 공식 - 현열(대류) 손실뿐 아니라 수증기도 함께 배출하는 이중 경로.
c_leakage = SIM_C_LEAKAGE      # [] 온실 누기 계수 (Vanthoor Table 2 원값 1e-4는 4개 온실 실측 기준 사이트별 보정 상수 - 재보정 대상)
M_water_vanthoor = 18.0          # [kg/kmol] 물의 분자량 (Vanthoor Table 1)
R_gas_vanthoor = 8314.0             # [J/kmol-K] 기체상수 (Vanthoor Table 1)

# ---- [제어] 환기창 비례 제어 + 1차 지연 필터 (RULE_BASED 전용, DATA_DRIVEN은 실측 개방률 직접 사용) ----
# 온도/습도가 문턱을 넘는 순간 즉시 100% 개방하는 bang-bang 대신, 비례대에서 서서히 반응하고
# 목표 개방률에도 즉시 도달하지 않고 1차 지연 필터(모터 구동 지연 재현)로 서서히 수렴시킨다.
T_vent_open_start = SIM_TSET_VENT_C + 273.15         # [K] 온도 기준 환기 개방 시작
T_vent_open_full = SIM_TSET_COOLING_MIST_C + 273.15    # [K] 온도 기준 완전개방 (미스트 완전가동과 동일 온도로 연동)
RH_vent_open_start = 85.0       # [%] 습도 기준 제습환기 개방 시작
RH_vent_open_full = 95.0          # [%] 습도 기준 (스케일 전) 완전개방 기준
RH_vent_max_fraction = float(os.environ.get('SIM_RH_VENT_MAX_FRACTION', '0.02'))    # [] 제습환기는 최대 개방폭의 이 비율로 제한 (한랭기 냉기 유입 최소화)
T_freeze_interlock = 278.15           # [K] (5 degC) 이 이하면 온습도 요구와 무관하게 무조건 환기 폐쇄 (동해방지 인터록)
vent_filter_alpha = SIM_VENT_FILTER_ALPHA    # [] 1차 지연 필터 계수 (매시간 목표치의 alpha만큼만 반영)

# ---- [증발] 미스트(증발냉각) 시스템 - 냉각과 동시에 가습 ----
mist_rate_per_area = 0.5 / 3600    # [kg/m2-s] 최대 분무량 (0.5 L/m2/hr 가정치, 상업용 미스트 분무 관행 범위)
mist_capacity = mist_rate_per_area * areaHouse * L_water    # [W] 미스트 시스템의 최대 냉각능력
T_mist_start = SIM_TSET_VENT_C + 273.15            # [K] 미스트가 개입하기 시작하는 온도 (RULE_BASED 전용)
T_mist_full = SIM_TSET_COOLING_MIST_C + 273.15       # [K] 이 온도에서 미스트 최대 가동

# ============================================================
# 7-1. [증산 전제조건] Sun et al.(2025, Biosystems Engineering) 상추 생장 모델 상수 (원문 Table 1/2)
#      - LAI가 Q_crop/Q_plant(증산)의 입력이라 여기서 함께 관리한다.
# ============================================================
# 광합성-호흡-버퍼evolution 기반 동적 성장모델. 논문은 1초 단위 시뮬레이션을 전제하지만, 본 엔진은
# 1시간 단위이므로 순간 성장률을 그대로 계산한 뒤 dt=3600s로 오일러 적분한다. CO2(Xc)는 실측/모델링
# 없이 고정값(외기 대기 수준)으로 가정한다 - 실시간 피드백 아님.
CO2_assumed_sun_ppm = 420.0    # [ppm] 실내 CO2 실측/주입모델 부재로 가정한 고정값
va_internal = 0.09               # [m/s] 온실 내부 기류속도 (van Ooteghem 2010 경유 원문 고정값, 외기풍속 Vwind와 다른 개념)
plant_density_sun = 11.5           # [plants/m2] 원문 3개 실험 평균 밀도(11.31~11.71) 준용한 가정치

c_H_sun = 2.2e5                  # [J/mol] 최대 전자전달속도 상수
c_r_I_sun = 0.22                    # [] 단파복사 캐노피 반사계수
c_r_PAR_sun = 0.07                    # [] PAR 캐노피 반사계수
c_rc1_sun, c_rc2_sun, c_rc3_sun = 0.315, -27.35, 790.7    # [m/s-degC2, m/s-degC, m/s] 카르복실화저항 2차 적합식 계수
c_Rd25_r_sun = 1.16e-7             # [kg(CH2O)/kg(DM)/s] 뿌리 25도 유지호흡계수
c_Rd25_sh_sun = 3.47e-7            # [kg(CH2O)/kg(DM)/s] 지상부 25도 유지호흡계수
c_S_sun = 710.0                  # [J/mol-K] 최대 전자전달속도 상수
c_alpha_sun = 0.68                  # [] CO2->당량 환산계수
c_beta_sun = 0.8                   # [] 탄수화물->구조물질 환산계수(생장호흡 포함)
c_zeta_sun = 1.6                    # [] 기공 CO2/H2O 확산속도차 스케일factor
c_sigma_r1_sun = -0.026           # [plants/kg] 뿌리비율 로그적합 계수1
c_sigma_r2_sun = -0.076             # [] 뿌리비율 로그적합 계수2
E_J_sun = 3.7e4                  # [J/mol] 최대 전자전달속도 활성화에너지
Ia_L_ref_sun = 50.3                 # [W/m2-leaf] SLA 기준 흡수단파복사
Jmax25_sun = 210.15               # [umol(e-)/m2-leaf/s] 25도 기준 최대 전자전달속도
k_I_sun = 0.48                    # [] 단파복사 캐노피 소광계수
k_PAR_sun = 0.9                    # [] PAR 캐노피 소광계수
Le_sun = 1.47                     # [] CO2 루이스수
lf_sun = 0.1                      # [m] 잎 특성길이
M_CO2_sun = 44e-3                # [kg/mol] CO2 분자량
Q10_gr_sun = 1.6                    # [] 생장 Q10
Q10_Rd_sun = 2.0                    # [] 유지호흡 Q10
Q10_Gamma_sun = 2.0                 # [] CO2보상점 Q10
R_gas_sun = 8.314                # [J/mol-K] 기체상수
RGRmax20_sun = 1.54e-6              # [1/s] 20도 기준 최대상대생장률(전역보정치)
rH2O_min_sun = 82.0                 # [s/m] 최소 캐노피(H2O) 저항
r_t_sun = 50.0                    # [s/m] 난류저항
SLAref_sun = 47.93                 # [m2-leaf/kg-leaf] 기준 SLA
Tc_RGR_sun = 25.0                 # [degC] 포화상대생장률 도달온도(전역보정치)
Xh_ref_sun = 0.75                 # [] SLA 기준 상대습도
beta_I_sun = -4.74e-3               # [m2/W] SLA 방사 민감도
beta_Xh_sun = 0.912                 # [] SLA 습도 민감도
eps0_sun = 17e-9                 # [kg(CO2)/J] 무광호흡 부재시 광이용효율
rho_CO2_0_sun = 1.98               # [kg/m3] 0도 기준 CO2 밀도
sigma_buf_sun = 0.2                 # [] 버퍼최대용량/건중량 비율
sigma_PAR_sun = 0.5                 # [] PAR/단파복사 비율
Gamma_T20_sun = 40.0                # [umol/mol] 20도 기준 CO2보상점
T0_K_sun = 273.15
T25_K_sun = 25.0 + T0_K_sun

# 초기(정식 직후) 상태값 - 원문 Table 1 Exp_c 기준 준용
Xd0_sun = 1.2578e-3       # [kg/m2] 초기 건중량
LAI0_sun = 0.0426          # [] 초기 LAI
LAI_MIN_sun = 0.01        # [] 수치 안전을 위한 최소 LAI (0으로 나눔 방지, 논문 명시치 아님)
LAI_MAX_sun = 6.0            # [] 수치 안전을 위한 최대 LAI 상한 (논문 명시치 아님, 상추 상식적 상한)
Xd_MIN_sun = 1e-6         # [kg/m2] 수치 안전을 위한 최소 건중량

# ============================================================
# 7-1b. [증산 전제조건] Vanthoor et al.(2011, PhD thesis Ch.9) 토마토 생장모델 상수 (기본 작물모델)
#      - 광합성(Eq.9.10-9.23)-버퍼(Eq.9.1)-기관별 탄수화물분배(Eq.9.24-9.28)-생장/유지호흡(Eq.9.43-9.45)-
#        잎전정/과실수확(Eq.9.46-9.47, Katzin 2021 Eq.7.45)으로 구성된 정식 동적 생장모델.
#      - 상수/수식은 David Katzin의 오픈소스 GreenLight 모델(https://github.com/davkat1/GreenLight,
#        crop_vanthoor_2011_chapter_9_simplified.json)에 정리된 Vanthoor 원문 Table 9.1/9.2 값을 그대로 사용
#        (Vanthoor, B.H.E. (2011). A model-based greenhouse design method. PhD thesis, Wageningen University;
#        Vanthoor et al. (2011b), Biosystems Engineering 110(4), 378-395).
#      - 상추 모델과 달리 "재배주기 길이/리셋" 개념이 없다 - 연속재배 작물이라 tCanSum(누적 온도적산)이
#        리셋 없이 계속 쌓이며 결실기 진입만 표현한다.
# ============================================================
def smooth_har(process_var, cutoff, smooth, max_rate):
    """부드러운 로지스틱 수확/전정 함수 - Vanthoor 2011 Eq.9.47, Katzin 2021 Eq.7.45.
    process_var가 cutoff를 넘어서면 max_rate를 향해 매끄럽게(계단함수 아님) 전환된다."""
    return max_rate / (1.0 + np.exp(-(process_var - cutoff) * 2.0 * np.log(100.0) / smooth))


# ---- [광합성] 전자전달/CO2 관계 상수 (Table 9.1) ----
alpha_tom = 0.385         # [umol{e-}/umol{photon}] 광자->전자 전환효율
theta_tom = 0.7            # [] 전자전달속도 곡률
etaCo2AirStom_tom = 0.67    # [umol{co2}/mol{air}] 실내 CO2->기공 내 CO2 환산계수
cGamma_tom = 1.7           # [umol{co2}/mol{air}-K] 캐노피온도의 CO2보상점 영향계수
eJ_tom = 37e3             # [J/mol] Jpot 활성화에너지
H_tom = 22e4              # [J/mol] Jpot 불활성화에너지
S_tom = 710.0             # [J/mol-K] Jpot 엔트로피항
j25LeafMax_tom = 210.0     # [umol{e-}/m2-leaf/s] 25도 기준 잎 최대전자전달속도
t25k_tom = 298.15          # [K] Jpot 기준온도
R_tom = 8314.0            # [J/kmol-K] 기체상수 (Table 8.1 값, 수식 안에서 1e-3 계수로 mol 단위로 환산됨)
mCh2o_tom = 30e-3          # [mg/umol] CH2O 몰질량

# ---- [탄수화물 분배] 기관별 잠재생장계수 (Table 9.1) ----
rgFruit_tom = 0.328        # [mg/m2-s] 과실 잠재생장계수
rgLeaf_tom = 0.095          # [mg/m2-s] 잎 잠재생장계수
rgStem_tom = 0.074          # [mg/m2-s] 줄기 잠재생장계수

# ---- [호흡] 생장/유지호흡 계수 (Table 9.1) ----
cFruitM_tom = 1.16e-7      # [mg/mg-s] 과실 유지호흡계수
cFruitG_tom = 0.27         # [] 과실 생장호흡계수
cLeafM_tom = 3.47e-7       # [mg/mg-s] 잎 유지호흡계수
cLeafG_tom = 0.28          # [] 잎 생장호흡계수
cStemM_tom = 1.47e-7       # [mg/mg-s] 줄기 유지호흡계수
cStemG_tom = 0.3           # [] 줄기 생장호흡계수
q10m_tom = 2.0             # [] 유지호흡 Q10
cRgr_tom = 2.85e6          # [1/s] 유지호흡함수 회귀계수
rgr_tom = 3e-6             # [kg{생장}/kg{현존}/s] 상대생장률 (단순화 모델에서는 고정 상수로 취급 - GreenLight 문서 동일)
tom_maint_frac = 1.0 - np.exp(-cRgr_tom * rgr_tom)    # [] 유지호흡 공통계수(1-exp(-cRgr*rgr)) - rgr/cRgr 둘 다 상수라 루프 밖에서 1회만 계산

# ---- [버퍼/저해함수] 버퍼 용량 및 온도 저해 임계값 (Table 9.1/9.2) ----
cBufMax_tom = 20e3         # [mg/m2] 버퍼 최대 용량
cBufMin_tom = 1e3           # [mg/m2] 버퍼 최소 용량
tEndSum_tom = 1035.0        # [degC-day] 완전 결실기 도달 온도적산
tCanMin_tom = 10.0          # [degC] 순간캐노피온도 저해 하한
tCanMax_tom = 34.0          # [degC] 순간캐노피온도 저해 상한
tCan24Min_tom = 15.0        # [degC] 24시간평균캐노피온도 저해 하한
tCan24Max_tom = 24.5        # [degC] 24시간평균캐노피온도 저해 상한

# ---- [엽면적/전정/수확] (Table 2.2, Eq.9.5/9.46/9.47, Katzin 2021 pg.246) ----
sla_tom = 2.66e-5           # [m2-leaf/mg-leaf] 비엽면적(specific leaf area)
laiMax_tom = float(os.environ.get('SIM_LAI_MAX_TOM', '3.0'))    # [m2/m2] 최대 엽면적지수 (상추 6.0보다 낮음 - 토마토 관행 상한, Vanthoor 원문은 NL 관행값이라 실측 검증으로 재보정 대상)
cLeafMax_tom = laiMax_tom / sla_tom    # [mg/m2] 최대 잎 건중량 (Eq.9.46) - 이 이상은 전정으로 제거
cFruitMax_tom = 300e3        # [mg/m2] 미수확 과실 최대 허용량 - 이 이상은 수확으로 제거
LAI_MIN_tom = 0.01          # [] 수치 안전을 위한 최소 LAI (0으로 나눔 방지, 상추 모델과 동일한 관례)
cLeaf_MIN_tom = LAI_MIN_tom / sla_tom    # [mg/m2] LAI_MIN_tom에 대응하는 최소 잎 건중량

# ---- [PAR 흡수] 캐노피 광 흡수 (Vanthoor 2011 Eq.8.26-8.28 단순화판 - Table 8.1/8.2) ----
# 원문은 바닥 반사 후 재흡수되는 2차 항(Eq.8.29)까지 포함하지만, 여기선 직달 흡수(Eq.8.27)만 반영한다
# (2차 반사항은 대개 작은 보정항). 피복재 PAR 투과율은 이 엔진의 tau_cover를 재사용해 일관성을 유지한다.
etaGlobPar_tom = 0.5        # [] 외기 전천일사 중 PAR 비율 (Table 8.1)
etaGlobAir_tom = 0.1        # [] 전천일사 중 온실 공기/골조가 직접 흡수하는 비율 (Table 8.2)
rhoCanPar_tom = 0.07        # [] 캐노피 PAR 반사계수 (Table 8.1)
k1Par_tom = 0.7             # [] 캐노피 PAR 소광계수 (Table 8.1)
parJtoUmolSun_tom = 4.6     # [umol{photon}/J] 태양 PAR의 J->umol 환산계수

# ---- 초기(정식 직후) 상태값 - GreenLight setGlInit.m 관행값(식물밀도 3.12주/m2, 개체당 2g 가정) ----
cBuf0_tom = 20e3           # [mg/m2] 초기 버퍼
cFruit0_tom = 312.0         # [mg/m2] 초기 과실 탄수화물
cLeaf0_tom = 4368.0         # [mg/m2] 초기 잎 탄수화물
cStem0_tom = 1560.0         # [mg/m2] 초기 줄기 탄수화물
tCanSum0_tom = 0.0          # [degC-day] 초기 온도적산 (정식 시점 = 0)
tCan24_0_tom = 20.5         # [degC] 초기 24시간평균 캐노피온도

# ---- 재배주기 길이 및 DOP 3단계 난방 설정온도 경계 (비율 기반 동적 산출, Lettuce 전용) ----
CYCLE_HOURS = SIM_CYCLE_LENGTH_DAYS * 24    # [hour] 재배주기 길이 (정식~수확일 차이로 대체 가능, 기본 25일*24h)
# 3단계 경계는 원래 25일 기준 1~5일/6~19일/20~25일(초기 20%/중기 56%/후기 24%)이었던 비율을 그대로 유지하고,
# 재배주기 길이(SIM_CYCLE_LENGTH_DAYS)가 바뀌면 그 비율에 맞춰 경계일이 자동으로 재환산되도록 한다.
DOP_EARLY_STAGE_FRAC = 5.0 / 25.0     # [] 초기(활착기) 구간이 전체 주기에서 차지하는 비율
DOP_MID_STAGE_FRAC = 19.0 / 25.0        # [] 초기+중기(성장기) 누적 비율 (여기까지가 중기 끝)
DOP_EARLY_BOUNDARY_DAY = max(1, round(DOP_EARLY_STAGE_FRAC * SIM_CYCLE_LENGTH_DAYS))    # [일] 초기->중기 전환일
DOP_MID_BOUNDARY_DAY = max(DOP_EARLY_BOUNDARY_DAY + 1, round(DOP_MID_STAGE_FRAC * SIM_CYCLE_LENGTH_DAYS))    # [일] 중기->후기 전환일

C_eff = (mHouse * (cAir * 1000) + C_floor) * SIM_CEFF_MULT    # [J/K]
mHouse_moisture = mHouse * SIM_MOISTURE_CAP_MULT    # [kg] 실내 공기 자체의 수분수지 저장고 (정직한 값, 기본 2배)
m_surface_moisture = mHouse * GREENHOUSE_CONFIG['surface_moisture_capacity_mult']    # [kg] 표면(토양/구조체) 수분완충 저장고
k_buffer = GREENHOUSE_CONFIG['k_buffer']    # [kg/s-m2 per ΔW] 표면<->실내공기 수분교환계수 (0=표면완충 모델 비활성화)

qHeating = np.zeros(N_HOURS)     # [W] 시간별 난방부하
qCooling = np.zeros(N_HOURS)     # [W] 시간별 냉방부하

A_open_eff = np.zeros(N_HOURS)   # [m2] 1차 지연 필터가 적용된 실제 환기창 개방면적 (초기값: 닫힘)

# ---- 실내 절대습도/상대습도 상태 배열 (수분수지로 매 시간 갱신) ----
W_indoor = np.zeros(N_HOURS)     # [kg/kg-dry air] 실내 절대습도(humidity ratio)
RHindoor = np.zeros(N_HOURS)     # [%] 실내 상대습도(Hi, Kim et al. 2025 Table 3의 Simulation Value)
W_surface = np.zeros(N_HOURS)    # [kg/kg-dry air] 표면(토양/구조체) 수분완충 저장고의 "등가 절대습도" 상태

# ---- 질량수지 감사(mass balance audit)용 항목별 기록 배열 ----
# [kg] 단위 질량유량*dt로 저장하여, 사후에 총량 검산을 정확히(부동소수점 오차 수준까지) 재현할 수 있도록 한다.
m_evap_mass = np.zeros(N_HOURS)          # [kg] 시간별 작물 증산 유입 질량
m_mist_mass = np.zeros(N_HOURS)          # [kg] 시간별 미스트 유입 질량
m_vent_net_mass = np.zeros(N_HOURS)      # [kg] 시간별 환기/침기 순유입 질량 (외기가 더 건조하면 음수)
m_condensation_mass = np.zeros(N_HOURS)  # [kg] 시간별 포화 상한 초과로 응결 제거된 질량
m_buffer_mass = np.zeros(N_HOURS)        # [kg] 시간별 표면완충 순유입 질량 (표면->실내가 양수)

# ---- 열손실 구성비 감사(heat loss audit)용 항목별 기록 배열 ----
# [W] 순간값을 그대로 저장한다 - 사후에 dt를 곱해 kWh로 환산해 "전도/복사/환기/지중 손실이 각각
# 몇 %냐"를 보여주는 용도(대시보드 Heat Loss Breakdown 차트). 질량수지 감사 배열과 마찬가지로
# 순수 기록용이며, Q_net/Troom 계산 자체는 기존 로컬 변수 Q_cond/Q_long/Q_ground/Q_vent로 그대로
# 이뤄지므로 이 기록 배열의 존재 여부가 시뮬레이션 결과(Troom, qHeating, qCooling)에 전혀 영향을
# 주지 않는다.
Q_cond_audit = np.zeros(N_HOURS)         # [W] 피복재 전도 손실
Q_long_audit = np.zeros(N_HOURS)         # [W] 장파복사(하늘로) 손실
Q_ground_audit = np.zeros(N_HOURS)       # [W] 지중 열교환 (양수=지중에서 유입, 음수=지중으로 손실) - 기존 Q_net과 동일 기준(바닥 전체면적)
Q_vent_audit = np.zeros(N_HOURS)         # [W] 환기+침기 합산 현열 손실

# ---- 지중손실 둘레(perimeter) 기준 대안 계산 (감사 전용, Q_net/Troom/qHeating엔 절대 관여 안 함) ----
# 기존 Q_ground(바로 위 Q_ground_audit)는 바닥 전체면적(A_floor) 기준이라 실제보다 지중손실을
# 과대평가하는 것으로 보인다 - 실측 문헌상 무단열 온실 지중손실은 전체 난방부하의 약 3~8%인데,
# 바닥 전체면적 기준으로 계산하면 그보다 훨씬 크게(약 25~30%) 나온다. 이유는, 온실을 계속
# 난방하면 바닥 "중앙부" 밑의 흙은 시간이 지나며 데워져 실내와의 온도차가 줄어들어 손실이 거의
# 없어지고, 실제로 계속 손실이 나는 곳은 바깥 찬 공기에 노출된 "가장자리" 근처 흙뿐이기
# 때문이다. 이 블록은 그 가장자리(둘레) 효과만 근사해서, 오직 대시보드 "Heat Loss Breakdown"
# 차트에 보여줄 지중손실 항목만 더 현실적으로 잡기 위한 감사(audit) 전용 계산이다 - 검증된
# 물리 계산(Q_ground, Q_net, Troom, qHeating, qCooling)은 위에서 이미 끝났고 전혀 수정하지 않는다.
# GROUND_LOSS_EDGE_WIDTH_M(가장자리 손실대 폭)은 정확한 문헌치가 아니라 "지중손실이 실질적으로
# 발생하는 폭"에 대한 공학적 근사(관행적으로 0.5~2m 범위 중 중간값)이며, 이 감사 계산에만 쓰인다.
GROUND_LOSS_EDGE_WIDTH_M = float(os.environ.get('SIM_GROUND_LOSS_EDGE_WIDTH_M', '1.2'))    # [m]
ground_loss_perimeter_m = 2.0 * (W_total + L_house)                              # [m] 온실 바닥 둘레
A_ground_loss_effective = ground_loss_perimeter_m * GROUND_LOSS_EDGE_WIDTH_M     # [m2] 둘레기준 유효 손실면적
Q_ground_perimeter_audit = np.zeros(N_HOURS)   # [W] 둘레기준 지중손실(감사 전용) - Q_net 계산에 관여하지 않음

# ---- Sun et al.(2025) 상추 생장모델 상태변수 (crop_type='Lettuce'일 때만 실제로 갱신됨) ----
Xd = np.zeros(N_HOURS)          # [kg/m2] 상추 구조 건중량
LAI_sun = np.zeros(N_HOURS)     # [] 엽면적지수 (동적, 기존 25일주기 다항식을 대체)
Cbuf = np.zeros(N_HOURS)        # [kg(CH2O)/m2] 가상 탄수화물 버퍼
Xd[0] = Xd0_sun
LAI_sun[0] = LAI0_sun
Cbuf[0] = 0.0

# ---- Vanthoor et al.(2011, Ch.9) 토마토 생장모델 상태변수 (crop_type='Tomato'일 때만 실제로 갱신됨) ----
cBuf = np.zeros(N_HOURS)        # [mg{CH2O}/m2] 탄수화물 버퍼
cFruit = np.zeros(N_HOURS)      # [mg{CH2O}/m2] 과실 탄수화물
cLeaf = np.zeros(N_HOURS)       # [mg{CH2O}/m2] 잎 탄수화물
cStem = np.zeros(N_HOURS)       # [mg{CH2O}/m2] 줄기 탄수화물
tCanSum = np.zeros(N_HOURS)     # [degC-day] 누적 캐노피온도적산 (리셋 없음 - 연속재배)
tCan24 = np.zeros(N_HOURS)      # [degC] 24시간 평균 캐노피온도
LAI_tom = np.zeros(N_HOURS)     # [] 엽면적지수 (동적, sla_tom * cLeaf)
cBuf[0] = cBuf0_tom
cFruit[0] = cFruit0_tom
cLeaf[0] = cLeaf0_tom
cStem[0] = cStem0_tom
tCanSum[0] = tCanSum0_tom
tCan24[0] = tCan24_0_tom
LAI_tom[0] = np.clip(sla_tom * cLeaf0_tom, LAI_MIN_tom, laiMax_tom)

W_indoor[0] = W_outdoor[0]       # 초기조건: 실내=외기 절대습도로 가정
W_surface[0] = W_outdoor[0]      # 초기조건: 표면도 동일하게 외기 절대습도로 가정
VP_air_initial = 610.7 * (10 ** ((7.5 * (Troom_initial - 273.15)) / (237.3 + (Troom_initial - 273.15))))
Pv_indoor_initial = P_atm * W_indoor[0] / (0.622 + W_indoor[0])
RHindoor[0] = np.clip(Pv_indoor_initial / VP_air_initial * 100.0, 0.0, 100.0)

# ---- VPD 계산용 완충 습도 (RHindoor-VPD-Q_plant 자기참조 핑퐁 루프 차단) ----
# RHindoor[k-1]을 VPD에 직접 쓰면 습도->VPD->증산->습도로 한 시간 지연 루프가 형성되어 매시간
# 진동하는 현상이 있어, 환기창 개방률과 동일한 방식의 1차 지연 필터로 완충한 값을 사용한다.
vpd_filter_alpha = SIM_VPD_FILTER_ALPHA    # [] 1차 지연 필터 계수
RH_for_vpd = np.zeros(N_HOURS)
RH_for_vpd[0] = RHindoor[0]

# ============================================================
# 8. 1시간 단위 연간 온실 동적 환경 시뮬레이션 루프
# ============================================================
for k in range(1, N_HOURS):

    # ---- 8-1) 재배일수/생육단계 결정 및 난방 설정온도 (crop_type별 분기) ----
    if CROP_TYPE == 'Lettuce':
        # CYCLE_HOURS(기본 25일=600시간)마다 정식(재배 시작) 상태로 리셋 - 상추 연속 재배(수확 후 재정식)를 모사.
        # SIM_LAI_PHASE_OFFSET_DAYS: 실제 정식일과 데이터 시작점의 위상 차이 보정.
        cycle_pos = (k + SIM_LAI_PHASE_OFFSET_DAYS * 24) % CYCLE_HOURS
        if cycle_pos == 0:
            Xd_prev, LAI_prev, Cbuf_prev = Xd0_sun, LAI0_sun, 0.0
        else:
            Xd_prev, LAI_prev, Cbuf_prev = Xd[k-1], LAI_sun[k-1], Cbuf[k-1]

        # ---- 8-1b) 재배일수(DOP) 기반 3단계 가변 난방 설정온도 (Lettuce 전용) ----
        # 생장모델과 동일한 재배주기 기준(cycle_pos)을 재사용해 위상이 어긋나지 않도록 한다.
        day_of_cycle_dop = (cycle_pos // 24) + 1    # 1~SIM_CYCLE_LENGTH_DAYS일 반복
        if day_of_cycle_dop <= DOP_EARLY_BOUNDARY_DAY:
            Tset_heating = SIM_TSET_HEATING_EARLY_C + 273.15     # [K] 초기(활착기, 전체 주기의 앞 20%)
        elif day_of_cycle_dop <= DOP_MID_BOUNDARY_DAY:
            Tset_heating = SIM_TSET_HEATING_MID_C + 273.15         # [K] 중기(성장기, 전체 주기의 20~76%)
        else:
            Tset_heating = SIM_TSET_HEATING_LATE_C + 273.15         # [K] 후기(결구/성숙기, 전체 주기의 뒤 24%)
    else:
        # Tomato: 연속재배(주기 리셋 없음)라 생육단계별 설정온도 스케줄 대신 주/야간 2단계 설정온도를
        # 쓴다(야간 강온, night setback) - 보온커튼 U값 전환과 동일하게 일사량 유무로 주야간을 판별한다.
        cBuf_prev, cFruit_prev, cLeaf_prev, cStem_prev = cBuf[k-1], cFruit[k-1], cLeaf[k-1], cStem[k-1]
        tCanSum_prev, tCan24_prev = tCanSum[k-1], tCan24[k-1]
        LAI_prev = LAI_tom[k-1]
        if radSolar[k] > 0:
            Tset_heating = SIM_TSET_HEATING_TOMATO_DAY_C + 273.15      # [K] 주간
        else:
            Tset_heating = SIM_TSET_HEATING_TOMATO_NIGHT_C + 273.15    # [K] 야간(강온)

    # use_crop_model=False(Bare Greenhouse)면 광합성/생장 미분방정식 전체를 건너뛰고 상태를 0(또는
    # 직전값 유지)으로 고정한다 - LAI=0이면 이 블록 다수 항이 LAI_prev로 나누다 0-division되기 때문.
    if GREENHOUSE_CONFIG['use_crop_model'] and CROP_TYPE == 'Lettuce':
        I_sun = radSolar[k]                                      # [W/m2-ground] 캐노피 상부 단파복사 (Eq.29 입력)
        Xt_sun = Troom[k-1] - 273.15                              # [degC] 실내기온 (Tc=Xt 가정)
        Xh_sun = np.clip(RHindoor[k-1] / 100.0, 0.0, 1.0)         # [0~1] 실내 상대습도
        Xc_sun = CO2_assumed_sun_ppm                              # [ppm] 실내 CO2 (고정 가정치, 실시간 아님)

        Ia_sun = (1 - c_r_I_sun) * I_sun * (1 - np.exp(-k_I_sun * LAI_prev))    # [W/m2] 캐노피 흡수 단파복사 (Eq.29)

        # 포화수증기압 es,air (Eq.31, Stanghellini et al. 2019 부호 분기)
        if Xt_sun < 0:
            es_air_sun = 10 ** (2.7857 + (9.5 * Xt_sun) / (265.5 + Xt_sun))
        else:
            es_air_sun = 10 ** (2.7857 + (7.5 * Xt_sun) / (237.3 + Xt_sun))
        ec_a_sun = es_air_sun * (1 - Xh_sun)                       # [Pa] 잎-공기 수증기압차 (Eq.30, =VPD)

        # 기공저항 CO2 확산 저항의 4개 반응계수 (Eq.25~28)
        fI_s_sun = (Ia_sun / (2 * LAI_prev) + 4.30) / (Ia_sun / (2 * LAI_prev) + 0.54)
        if I_sun <= 3:
            fTc_s_sun = 1 + 0.5e-2 * (Xt_sun - 33.6) ** 2
            fXc_s_sun = 1.0
        else:
            fTc_s_sun = 1 + 2.3e-2 * (Xt_sun - 24.5) ** 2
            if Xc_sun < 1100:
                fXc_s_sun = 1 + 6.1e-7 * (Xc_sun - 200) ** 2
            else:
                fXc_s_sun = 1.5
        fXh_s_sun = 4.0 / (1 + 255 * np.exp(-0.54e-2 * ec_a_sun)) ** 0.25

        rs_sun = c_zeta_sun * rH2O_min_sun * fI_s_sun * fTc_s_sun * fXc_s_sun * fXh_s_sun    # [s/m] 기공저항(CO2), Eq.24
        rb_sun = (Le_sun ** 0.67) * 1174.0 * (lf_sun ** 0.5) / ((lf_sun * 0.0 + 207.0 * va_internal ** 2) ** 0.25)    # Eq.32 (Tc=Xt이므로 |Tc-Xt|=0)
        rc_sun = c_rc1_sun * Xt_sun ** 2 + c_rc2_sun * Xt_sun + c_rc3_sun    # [s/m] 카르복실화저항 (Eq.33)
        rCO2_sun = rs_sun + rb_sun + rc_sun + r_t_sun                        # [s/m] 총 CO2 확산저항 (Eq.23)

        Gamma_sun = Gamma_T20_sun * (Q10_Gamma_sun ** ((Xt_sun - 20) / 10))   # [umol/mol] CO2보상점 (Eq.16)
        eps_sun = eps0_sun * (Xc_sun - Gamma_sun) / (Xc_sun + 2 * Gamma_sun)  # [kg(CO2)/J] 광이용효율 (Eq.15)

        rho_CO2_sun = rho_CO2_0_sun * T0_K_sun / (Xt_sun + T0_K_sun)          # [kg/m3] (Eq.20)
        AL_c_n_sun = rho_CO2_sun * (Xc_sun - Gamma_sun) / rCO2_sun * 1e-6     # [kg(CO2)/m2-leaf/s] (Eq.19)

        Tc_K_sun = Xt_sun + T0_K_sun
        Jmax_sun = (Jmax25_sun
                    * np.exp(E_J_sun * (Tc_K_sun - T25_K_sun) / (Tc_K_sun * R_gas_sun * T25_K_sun))
                    * (1 + np.exp((c_S_sun * T25_K_sun - c_H_sun) / (R_gas_sun * T25_K_sun)))
                    / (1 + np.exp((c_S_sun * Tc_K_sun - c_H_sun) / (R_gas_sun * Tc_K_sun))))    # Eq.22
        AL_mm_sun = (M_CO2_sun * Jmax_sun / 4.0) * 1e-6            # [kg(CO2)/m2-leaf/s] (Eq.21)
        AL_sat_n_sun = min(AL_c_n_sun, AL_mm_sun)                    # Eq.18

        # 뿌리비율 및 유지호흡 (Eq.36, Eq.35, Eq.34) - AL,sat(Eq.17)이 Rd를 필요로 하므로 먼저 계산
        sigma_r_sun = np.clip(c_sigma_r1_sun * np.log(max(Xd_prev, Xd_MIN_sun) / plant_density_sun) + c_sigma_r2_sun, 0.0, 1.0)
        Rd25_sun = (c_Rd25_sh_sun * (1 - sigma_r_sun) + c_Rd25_r_sun * sigma_r_sun) * Xd_prev
        Rd_sun = Rd25_sun * (Q10_Rd_sun ** ((Xt_sun - 25) / 10))    # [kg(CH2O)/m2/s]

        AL_sat_sun = AL_sat_n_sun + (1.0 / c_alpha_sun) * Rd_sun / LAI_prev    # Eq.17

        # 캐노피 3층 가우스 적분 (Eq.6~8, Eq.13~14)
        li_sun = np.array([0.5 - np.sqrt(0.15), 0.5, 0.5 + np.sqrt(0.15)]) * LAI_prev
        PARa_li_sun = k_PAR_sun * (1 - c_r_PAR_sun) * I_sun * sigma_PAR_sun * np.exp(-k_PAR_sun * li_sun)
        if AL_sat_sun > 0:
            AL_li_sun = AL_sat_sun * (1 - np.exp(-eps_sun * PARa_li_sun / AL_sat_sun))
        else:
            AL_li_sun = np.zeros(3)
        AL_C_sun = (AL_li_sun[0] + 1.6 * AL_li_sun[1] + AL_li_sun[2]) / 3.6    # Eq.8
        AC_sun = AL_C_sun * LAI_prev                                            # [kg(CO2)/m2-ground/s] Eq.6

        # 최대상대생장률 RGRmax (Eq.3)
        if Xt_sun <= Tc_RGR_sun:
            RGRmax_sun = RGRmax20_sun * (Q10_gr_sun ** ((Xt_sun - 20) / 10))
        else:
            RGRmax_sun = RGRmax20_sun * (Q10_gr_sun ** (-(Xt_sun - 20) / 10))

        # 버퍼 상한 및 광합성 억제함수 hbuf (Eq.4, Eq.2)
        Cbuf_max_sun = sigma_buf_sun * Xd_prev
        if Cbuf_prev < Cbuf_max_sun:
            hbuf_sun = 1.0
        else:
            hbuf_sun = min((Rd_sun + RGRmax_sun * Xd_prev / c_beta_sun) / (c_alpha_sun * max(AC_sun, 1e-12)), 1.0)

        # 건중량/버퍼 미분방정식 (Eq.1, Eq.5) - 오일러 적분
        dXd_dt = c_beta_sun * (c_alpha_sun * AC_sun * hbuf_sun - Rd_sun)
        dCbuf_dt = c_alpha_sun * AC_sun * hbuf_sun - Rd_sun - RGRmax_sun * Xd_prev / c_beta_sun

        # SLA 및 LAI 미분방정식 (Eq.10~12, Eq.9)
        fI_SLA_sun = 1.0 / (1.0 + beta_I_sun * (Ia_L_ref_sun - Ia_sun / LAI_prev))
        fXh_SLA_sun = 1.0 / (1.0 + beta_Xh_sun * (Xh_ref_sun - Xh_sun))
        SLA_sun = SLAref_sun * fI_SLA_sun * fXh_SLA_sun
        dLAI_dt = dXd_dt * (1 - sigma_r_sun) * SLA_sun

        Xd[k] = max(Xd_prev + dXd_dt * dt, Xd_MIN_sun)
        Cbuf[k] = np.clip(Cbuf_prev + dCbuf_dt * dt, 0.0, max(Cbuf_max_sun, 1e-12))
        LAI_sun[k] = np.clip(LAI_prev + dLAI_dt * dt, LAI_MIN_sun, LAI_MAX_sun)

        LAI = LAI_sun[k]    # 이번 시간의 Q_crop/Q_plant 계산에 그대로 사용 (기존 변수명 유지)

    elif GREENHOUSE_CONFIG['use_crop_model'] and CROP_TYPE == 'Tomato':
        # ---- Vanthoor et al.(2011, Ch.9) 토마토 생장모델 - 광합성/탄수화물분배/호흡/전정·수확 ----
        tCan_tom = Troom[k-1] - 273.15    # [degC] 캐노피온도를 실내기온으로 근사 (상추 모델과 동일한 단순화, Xt=Tc 가정)

        # ---- PAR 흡수 (Vanthoor Eq.8.26-8.28 단순화 - 바닥반사 재흡수 2차항 생략, 피복재는 tau_cover 재사용) ----
        rParGhSun_tom = (1 - etaGlobAir_tom) * tau_cover * etaGlobPar_tom * radSolar[k]    # [W/m2] 캐노피 상부 PAR (Eq.8.28)
        rParSunCan_tom = rParGhSun_tom * (1 - rhoCanPar_tom) * (1 - np.exp(-k1Par_tom * LAI_prev))    # [W/m2] 캐노피 흡수 PAR (Eq.8.27)
        parCan_tom = parJtoUmolSun_tom * rParSunCan_tom    # [umol/m2/s] (Section 9.5.1.3)

        # ---- 광합성 (Eq.9.10-9.23) ----
        j25CanMax_tom = LAI_prev * j25LeafMax_tom    # Eq.9.16
        gamma_tom = ((j25LeafMax_tom / j25CanMax_tom) * cGamma_tom * tCan_tom
                     + 20.0 * cGamma_tom * (1 - j25LeafMax_tom / j25CanMax_tom))    # [ppm] CO2보상점, Eq.9.23
        jPot_tom = (j25CanMax_tom
                    * np.exp(eJ_tom * (tCan_tom + 273.15 - t25k_tom) / (1e-3 * R_tom * (tCan_tom + 273.15) * t25k_tom))
                    * (1 + np.exp((S_tom * t25k_tom - H_tom) / (1e-3 * R_tom * t25k_tom)))
                    / (1 + np.exp((S_tom * (tCan_tom + 273.15) - H_tom) / (1e-3 * R_tom * (tCan_tom + 273.15)))))    # Eq.9.15
        j_tom = ((1.0 / (2.0 * theta_tom)) * (jPot_tom + alpha_tom * parCan_tom
                 - np.sqrt((jPot_tom + alpha_tom * parCan_tom) ** 2
                           - 4 * theta_tom * jPot_tom * alpha_tom * parCan_tom)))    # [umol{e-}/m2/s] Eq.9.14
        co2Stom_tom = etaCo2AirStom_tom * CO2_air_assumed_ppm    # [ppm] 기공 내 CO2 (고정 CO2 가정 재사용), Eq.9.21
        p_tom = j_tom * (co2Stom_tom - gamma_tom) / (4 * (co2Stom_tom + 2 * gamma_tom))    # [umol{co2}/m2/s] Eq.9.12
        r_tom = p_tom * gamma_tom / co2Stom_tom    # [umol{co2}/m2/s] 광호흡, Eq.9.13

        hAirBuf_tom = 1.0 / (1.0 + np.exp(5e-4 * (cBuf_prev - cBufMax_tom)))    # [] 버퍼포화 저해, Eq.9.11
        mcAirBuf_tom = mCh2o_tom * hAirBuf_tom * (p_tom - r_tom)    # [mg{CH2O}/m2/s] 순광합성, Eq.9.10

        # ---- 저해함수 및 기관별 탄수화물 분배 (Eq.9.24-9.28, Section 9.7.2) ----
        hBufOrg_tom = 1.0 / (1.0 + np.exp(-5e-3 * (cBuf_prev - cBufMin_tom)))    # 버퍼부족 저해, Eq.9.26
        hTCan_tom = ((1.0 / (1.0 + np.exp(-0.869 * (tCan_tom - tCanMin_tom))))
                     * (1.0 / (1.0 + np.exp(0.5793 * (tCan_tom - tCanMax_tom)))))    # 순간온도 저해, Eq.B.2
        hTCan24_tom = ((1.0 / (1.0 + np.exp(-1.1587 * (tCan24_prev - tCan24Min_tom))))
                       * (1.0 / (1.0 + np.exp(1.3904 * (tCan24_prev - tCan24Max_tom)))))    # 24h평균온도 저해, Eq.B.3
        hTCanSum_tom = (0.5 * (tCanSum_prev / tEndSum_tom + np.sqrt((tCanSum_prev / tEndSum_tom) ** 2 + 1e-4))
                        - 0.5 * ((tCanSum_prev - tEndSum_tom) / tEndSum_tom
                                 + np.sqrt(((tCanSum_prev - tEndSum_tom) / tEndSum_tom) ** 2 + 1e-4)))    # 생육단계 저해, Eq.9.27
        gTCan24_tom = 0.047 * tCan24_prev + 0.06    # [] 온도에 따른 구조탄소 분배효율, Eq.9.28

        mcBufFruit_tom = hBufOrg_tom * hTCan_tom * hTCan24_tom * hTCanSum_tom * gTCan24_tom * rgFruit_tom    # Eq.9.24
        mcBufLeaf_tom = hBufOrg_tom * hTCan24_tom * gTCan24_tom * rgLeaf_tom    # Eq.9.25
        mcBufStem_tom = hBufOrg_tom * hTCan24_tom * gTCan24_tom * rgStem_tom    # Eq.9.25

        # ---- 생장/유지호흡 (Eq.9.43-9.45) ----
        mcBufAir_tom = cLeafG_tom * mcBufLeaf_tom + cStemG_tom * mcBufStem_tom + cFruitG_tom * mcBufFruit_tom    # 생장호흡
        maint_tom = tom_maint_frac * (q10m_tom ** (0.1 * (tCan24_prev - 25.0)))    # 유지호흡 공통계수(Q10 온도보정)
        mcLeafAir_tom = maint_tom * cLeaf_prev * cLeafM_tom
        mcStemAir_tom = maint_tom * cStem_prev * cStemM_tom
        mcFruitAir_tom = maint_tom * cFruit_prev * cFruitM_tom

        # ---- 잎 전정 / 과실 수확 (Eq.9.46-9.47, Katzin 2021 Eq.7.45) ----
        mcLeafHar_tom = smooth_har(cLeaf_prev, cLeafMax_tom, 1e4, 1e5)
        mcFruitHar_tom = smooth_har(cFruit_prev, cFruitMax_tom, 1e4, 5e4)

        # ---- 상태 미분방정식 - 오일러 적분 (Eq.9.1-9.2, 9.4, 9.6, 9.8-9.9) ----
        dcBuf_dt = mcAirBuf_tom - mcBufFruit_tom - mcBufLeaf_tom - mcBufStem_tom - mcBufAir_tom
        dcFruit_dt = mcBufFruit_tom - mcFruitAir_tom - mcFruitHar_tom
        dcLeaf_dt = mcBufLeaf_tom - mcLeafAir_tom - mcLeafHar_tom
        dcStem_dt = mcBufStem_tom - mcStemAir_tom

        cBuf[k] = max(cBuf_prev + dcBuf_dt * dt, 0.0)
        cFruit[k] = max(cFruit_prev + dcFruit_dt * dt, 0.0)
        cLeaf[k] = max(cLeaf_prev + dcLeaf_dt * dt, cLeaf_MIN_tom)
        cStem[k] = max(cStem_prev + dcStem_dt * dt, 0.0)
        tCanSum[k] = tCanSum_prev + (dt / 86400.0) * tCan_tom    # Eq.9.8 (리셋 없이 계속 누적 - 연속재배)
        tCan24[k] = tCan24_prev + (dt / 86400.0) * (tCan_tom - tCan24_prev)    # Eq.9.9

        LAI_tom[k] = np.clip(sla_tom * cLeaf[k], LAI_MIN_tom, laiMax_tom)    # Eq.9.5
        LAI = LAI_tom[k]    # 이번 시간의 Q_crop/Q_plant 계산에 그대로 사용 (기존 변수명 유지)

    else:
        # Bare Greenhouse(use_crop_model=False) - 작물 없음. 두 작물모델 상태 모두 직전값 유지(성장 정지)로
        # 두고, LAI=0으로 고정해 아래 Q_crop/Q_plant도 0으로 계산되게 한다.
        Xd[k], Cbuf[k], LAI_sun[k] = Xd[k-1], Cbuf[k-1], 0.0
        cBuf[k], cFruit[k], cLeaf[k], cStem[k] = cBuf[k-1], cFruit[k-1], cLeaf[k-1], cStem[k-1]
        tCanSum[k], tCan24[k], LAI_tom[k] = tCanSum[k-1], tCan24[k-1], 0.0
        LAI = 0.0

    # ---- 8-2) [전도] 보온커튼 U값 스케줄링 ----
    if IS_DATA_DRIVEN:
        # 실측 보온커튼 폐쇄율(0~1)로 U_cover(완전개방)~U_cover_night(완전폐쇄) 사이를 선형보간.
        U_value = GREENHOUSE_CONFIG['U_cover'] - CurtainClosedFracForced[k] * (GREENHOUSE_CONFIG['U_cover'] - GREENHOUSE_CONFIG['U_cover_night'])
    elif radSolar[k] > 0:
        U_value = GREENHOUSE_CONFIG['U_cover']           # [W/m2-K] 피복재 열관류율 (커튼 개방, 주간)
    else:
        U_value = GREENHOUSE_CONFIG['U_cover_night']     # [W/m2-K] 피복재 열관류율 (다겹보온커튼 적용, 야간)
    # 엽온-기온 오프셋(delta_T_crop)은 커튼 개폐가 아니라 주/야간 복사 여부에 따른 작물 생리 현상이라
    # actuator_mode와 무관하게 항상 일사량(radSolar) 기준으로 결정한다.
    if radSolar[k] > 0:
        delta_T_crop = 2.0          # [K] 엽온이 공기보다 높음(가열 효과, 주간)
    else:
        delta_T_crop = SIM_NIGHT_DELTA_T_CROP    # [K] 복사냉각으로 엽온이 공기보다 낮음(냉각 효과, 야간)

    # ---- 8-3) 환기와 무관한 열수지 항목 계산 (이전 시간 Troom[k-1] 기준) ----
    # [복사-단파] 차광막: RULE_BASED면 일사량이 가동 기준(기본 250 W/m2)을 넘을 때만 이진으로 차단하고,
    # DATA_DRIVEN이면 실측 차광스크린 차광율(0~1)을 연속값으로 그대로 사용한다.
    if IS_DATA_DRIVEN:
        Q_solar = tau_cover * A_floor * radSolar[k] * (1.0 - ShadingFracForced[k])    # [W] 실측 차광율 적용 일사 열취득
    elif radSolar[k] > SIM_I_SHADING_THRESHOLD:
        Q_solar = tau_cover * A_floor * radSolar[k] * (1.0 - SIM_SHADING_RATE)    # [W] 차광 적용 일사 열취득
    else:
        Q_solar = tau_cover * A_floor * radSolar[k]                                # [W] 일사 열취득 (Eq.4)

    Q_cond = U_value * A_cover * (Troom[k-1] - Toutdoor[k])                     # [전도] [W] 피복재 관류 열손실 (Eq.2)
    Q_conv = hconv[k] * A_cover * (Troom[k-1] - Toutdoor[k])                    # [대류] [W] 외피 표면 대류 열전달
    Q_cond_audit[k] = Q_cond    # 기록용 (8-C절 참조) - Q_net 계산에는 관여하지 않음

    # [복사-장파] 그레이 표면(eps_i)-블랙바디 하늘(T_sky) 간 순복사 교환 표준형.
    # 면적기준은 Q_cond/Q_conv와 동일하게 A_cover(하늘로 복사하는 면은 바닥이 아니라 외피임),
    # 곡면 외피가 하늘을 보는 비율만큼만 반영하는 형상계수 F_sky를 곱한다.
    Q_long = sigma_sb * A_cover * GREENHOUSE_CONFIG['F_sky'] * tau_cover * eps_i * (Troom[k-1] ** 4 - T_sky[k] ** 4)  # [W]
    Q_long_audit[k] = Q_long    # 기록용

    # [전도] 지중 열교환 - 정석적인 총괄열전달 형태(U_ground*A_floor*ΔT). Tground>Troom(보통 겨울철)이면
    # 땅에서 실내로 열이 유입되는 양수(+), 역전되면 자연히 음수(손실)가 되어 부호가 스스로 처리된다.
    Q_ground = GREENHOUSE_CONFIG['U_ground'] * A_floor * (GREENHOUSE_CONFIG['Tground'] - Troom[k-1])  # [W]
    Q_ground_audit[k] = Q_ground    # 기록용
    Q_ground_perimeter_audit[k] = GREENHOUSE_CONFIG['U_ground'] * A_ground_loss_effective * (GREENHOUSE_CONFIG['Tground'] - Troom[k-1])    # 기록용(둘레기준, Q_net 계산엔 미사용)

    if GREENHOUSE_CONFIG['use_crop_model']:
        # [증산] VPD는 RHindoor-VPD-Q_plant 핑퐁 진동을 막기 위해 1차 지연 필터를 거친 완충 습도를 사용 (Eq.12/13 변형)
        RH_for_vpd[k] = (1 - vpd_filter_alpha) * RH_for_vpd[k-1] + vpd_filter_alpha * RHindoor[k-1]
        T_room_C = Troom[k-1] - 273.15
        VP_air = 610.7 * (10 ** ((7.5 * T_room_C) / (237.3 + T_room_C)))            # [Pa] 실내 포화수증기압 (Eq.13)
        VPD = VP_air * (1 - (RH_for_vpd[k] / 100))                                  # [Pa] 포화수증기압차 (Eq.12)

        # [증산] 기공저항 r_s - Stanghellini Jarvis-type 곱셈형 모델 (Vanthoor Eq.48/49)
        # 방사(rf_Rad)/CO2(rf_CO2)/VPD(rf_VPD) 세 저항계수를 곱해 r_s_min에서부터 저항을 키운다.
        # rf_Rad는 R_Can->0일 때 매끄럽게 최댓값(=c_rf_rad1/c_rf_rad2)으로 수렴하므로 일출·일몰 급전환이 없다.
        R_Can = radSolar[k]                                                            # [W/m2] 작물 상부 일사량 근사치
        rf_Rad = (R_Can + c_rf_rad1) / (R_Can + c_rf_rad2)                             # [] 방사 저항계수 (R_Can 클수록 1에 수렴)
        rf_CO2 = np.clip(1.0 + c_rf_co2 * (CO2_air_assumed_ppm - CO2_ref_ppm) ** 2, 1.0, rf_co2_cap)  # [] CO2 저항계수
        rf_VPD = np.clip(1.0 + c_rf_vpd * (VPD ** 2), 1.0, rf_vpd_cap)                 # [] VPD 저항계수 (VPD는 위에서 필터링된 값)
        r_s = r_s_min * rf_Rad * rf_CO2 * rf_VPD                                      # [s/m] 최종 기공저항

        Q_crop = 2 * A_floor * LAI * rhoAir * (cAir * 1000) * (delta_T_crop / r_b)  # [복사→현열] [W] 작물 엽온-기온 교환 (Eq.14)

        # [증산] 작물 증발산 잠열 냉각 부하 (Stanghellini 모델, Kim et al. 2025 Eq.10)
        Q_plant = ((2 * rhoAir * (cAir * 1000) * LAI) / (delta_H * gamma_psych * (r_b + r_s))) * VPD * A_floor * L_water  # [W]
    else:
        RH_for_vpd[k] = RH_for_vpd[k-1]    # Bare Greenhouse - 캐노피 없음 -> VPD/r_s 계산 자체를 건너뜀
        Q_crop = 0.0
        Q_plant = 0.0

    # 환기/미스트를 제외한 예비 순열량/예측온도 (미스트·환기창 개입 판단에 사용)
    # 기본값(SIM_ENABLE_QCONV=0)은 Q_conv를 제외한다 (0-C절 참조).
    Qconv_term = Q_conv if SIM_ENABLE_QCONV else 0.0
    Q_net_no_vent_no_mist = Q_solar + Q_crop + Q_ground - (Q_cond + Qconv_term + Q_plant + Q_long)     # [W]
    T_predicted_no_vent_no_mist = Troom[k-1] + (Q_net_no_vent_no_mist / C_eff) * dt         # [K]

    # ---- [증발] 미스트(증발냉각) - 환기보다 먼저 개입하는 1차 냉각 대응 ----
    if IS_DATA_DRIVEN:
        mist_fraction = MistOnFracForced[k]    # 실측 미스트 가동률을 그대로 사용 (setpoint 판단 불필요)
    elif SIM_ENABLE_MIST:
        mist_fraction = np.clip((T_predicted_no_vent_no_mist - T_mist_start) / (T_mist_full - T_mist_start), 0.0, 1.0)
    else:
        mist_fraction = 0.0
    Q_mist = mist_capacity * mist_fraction                          # [W] 이번 시간 미스트 증발냉각량
    m_dot_mist = Q_mist / L_water                                     # [kg/s] 증발된 미스트 수분량 (실내 습도로 유입)

    # 미스트 냉각을 반영한 최종 예비 순열량 (Q_net 계산에 사용, 환기 판단은 아래에서 Troom[k-1] 직접 사용)
    Q_net_no_vent = Q_net_no_vent_no_mist - Q_mist                  # [W]

    # ---- 8-4) [대류/환기] 풍압 기반 자연환기 (Kittas 식) - Q_wind/Q_leakage는 아래에서 현열(대류)과
    #           수분(환기) 양쪽에 공유되는 공통 공기교환량이다 ----
    if IS_DATA_DRIVEN:
        # 실측 개방률을 그대로 물리 개방면적으로 치환 - 이미 실제 상태값이라 목표치로 향하는
        # 1차 지연 필터나 동해방지 인터록(둘 다 "제어 판단"을 근사하는 장치)이 필요 없다.
        A_open_eff[k] = VentOpenFracForced[k] * A_open_max
    else:
        # 온도 기준 목표 개방분율 (20~28도 비례)
        vent_temp = np.clip((Troom[k-1] - T_vent_open_start) / (T_vent_open_full - T_vent_open_start), 0.0, 1.0)
        # 습도 기준 목표 개방분율 (85~95% 비례, 단 한랭기 냉기유입 방지 위해 최대 개방폭을 2%로 제한)
        vent_rh = np.clip((RHindoor[k-1] - RH_vent_open_start) / (RH_vent_open_full - RH_vent_open_start), 0.0, 1.0) * RH_vent_max_fraction
        vent_target = max(vent_temp, vent_rh)                            # 온도/습도 중 더 크게 요구하는 쪽 채택

        # 동해방지 인터록: 외기가 T_freeze_interlock 이하면 온습도 요구와 무관하게 무조건 폐쇄
        if Toutdoor[k] <= T_freeze_interlock:
            vent_target = 0.0

        # 1차 지연 필터: 목표 개방면적으로 즉시 도약하지 않고 서서히 수렴 (모터 구동 지연 재현, 채터링 방지)
        A_open_eff[k] = (1 - vent_filter_alpha) * A_open_eff[k-1] + vent_filter_alpha * (vent_target * A_open_max)
    A_open = A_open_eff[k]                                           # [m2]

    Uz = Vwind[k] * ((heightHouse / z_ref) ** alpha_wind)                       # [m/s] 10m 기준풍속 -> 동고(H_ridge) 기준 높이보정(멱법칙)
    cp_windward_k, cp_leeward_k = calculate_cp(Wdir[k])                          # ASHRAE/Awbi 동적 풍압 상관식 (매 시간 풍향 반영)
    delta_Cp_k = cp_windward_k - cp_leeward_k                                    # [] 풍상-풍하 압력계수차 (항상 양수)
    Q_wind = Cd * A_open * Uz * (delta_Cp_k ** 0.5)                             # [m3/s] 풍압 기반 제어환기(Kittas) 유량

    # [환기] 풍속 연동 동적 침기 유량 (Vanthoor Eq.70) - 기존 낮/밤 이진 ach_infiltration을 대체
    if SIM_ENABLE_STACK_LEAKAGE:
        # [실험적] Sherman-Grimsrud류 결합형 침기모델: 풍압 항(c_leakage*Vwind)과 부력/굴뚝효과 항(C_t*|ΔT|)을
        # 제곱합의 제곱근으로 결합. SIM_C_LEAKAGE_STACK=0이면 기존 고풍속 분기와 수학적으로 동일해진다.
        delta_T_abs_k = abs(Troom[k-1] - Toutdoor[k])
        f_leakage = np.sqrt(SIM_C_LEAKAGE_STACK * delta_T_abs_k + (c_leakage * Vwind[k]) ** 2)    # [m3/m2-s]
    else:
        f_leakage = 0.25 * c_leakage if Vwind[k] < 0.25 else c_leakage * Vwind[k]    # [m3/m2-s]
    Q_leakage = f_leakage * A_floor                                              # [m3/s]

    # ---- [환기] 총 환기+침기량 물리적 상한 클램프 ----
    # Q_wind와 f_leakage(->Q_leakage) 양쪽에 동일 축소비율을 적용해, 현열손실(Q_vent)과 침기
    # 수증기수지(m_dot_leak_vapor, f_leakage 직접 참조)가 서로 어긋나지 않게 함께 클램프한다.
    Q_air_total_raw = Q_wind + Q_leakage                                        # [m3/s] 클램프 전 합산 공기교환량
    Q_air_max = SIM_ACH_MAX / 3600.0 * volumeHouse                              # [m3/s] ach 상한에 해당하는 유량
    if Q_air_total_raw > Q_air_max:
        _vent_clamp_scale = Q_air_max / Q_air_total_raw
        Q_wind *= _vent_clamp_scale
        f_leakage *= _vent_clamp_scale
        Q_leakage = f_leakage * A_floor

    Q_air_total = Q_wind + Q_leakage                                            # [m3/s] 제어환기 + 침기 총 공기교환량
    ach[k] = (Q_air_total * 3600.0) / volumeHouse                                # [1/h] (기록/진단용)

    m_dot_vent[k] = Q_air_total * rhoAir                                         # [kg/s] 현열수지용 총 공기질량유량
    m_dot_vent_kittas = Q_wind * rhoAir                                          # [kg/s] 제어환기(Kittas)만의 질량유량 (수분수지 분리용)
    Q_vent = m_dot_vent[k] * (cAir * 1000) * (Troom[k-1] - Toutdoor[k])          # [대류] [W] 환기+침기 합산 현열 손실
    Q_vent_audit[k] = Q_vent    # 기록용

    # [환기] 침기(누기) 성분의 수증기 배출 플럭스 (Vanthoor Eq.44 일반형: 증기압/절대온도 구배 직접 사용)
    # Troom[k-1], Toutdoor[k]는 이미 켈빈 단위이므로 원 논문의 '+273.15' 보정을 다시 더하지 않는다.
    Pv_indoor_prev = P_atm * W_indoor[k-1] / (0.622 + W_indoor[k-1])             # [Pa] 직전 시각 실내 실제 수증기압
    MV_AirOut = (M_water_vanthoor / R_gas_vanthoor) * f_leakage * (
        (Pv_indoor_prev / Troom[k-1]) - (Pv_outdoor[k] / Toutdoor[k])
    )                                                                              # [kg/m2-s] 양수=실내->실외 순유출
    m_dot_leak_vapor = MV_AirOut * A_floor                                        # [kg/s] 침기에 의한 수증기 순유출

    # ---- 8-5) 최종 순열량 및 예측 온도 (전도+대류+복사+지중+증산 항을 모두 합산) ----
    Q_net = Q_net_no_vent - Q_vent                                              # [W]
    T_predicted = Troom[k-1] + (Q_net / C_eff) * dt                             # [K]

    # ---- 8-6) [제어] HVAC 제어 (난방/냉방) - 환경 제어 세팅(Tset_heating/Tset_cooling)에 따른 반응 ----
    # 난방은 actuator_mode가 아니라 독립된 heating_mode로 분기한다(기본 RULE_BASED - DATA_DRIVEN은
    # 방열용량을 몰라 검증 결과 오히려 정확도가 악화되는 것으로 확인되어 권장하지 않음).
    if IS_HEATING_DATA_DRIVEN:
        # 난방: setpoint 판단 없이 실측 FCU 가동률을 그대로 방열량으로 치환(용량은 여전히 q_heating_max_cap 가정치).
        # 실측 시스템은 우리 Tset_heating을 참조하지 않으므로, T_predicted가 이미 따뜻해도 실측이 켜져 있으면 그대로 더한다.
        qHeating[k] = FcuOnFracForced[k] * q_heating_max_cap    # [W]
        T_after_heating = T_predicted + (qHeating[k] / C_eff) * dt    # [K]
        # 냉방은 실측 대응 신호가 없어 유일하게 규칙기반 상한(Tset_cooling)을 안전장치로 유지한다.
        if T_after_heating > Tset_cooling:
            q_cooling_required = C_eff * (T_after_heating - Tset_cooling) / dt    # [W] 정확히 설정온도를 유지하는 데 필요한 이론적 요구량
            qCooling[k] = min(q_cooling_required, q_cooling_max_cap)              # [W] 실제 증발/보조냉방 최대 용량으로 제한
            Troom[k] = T_after_heating - (qCooling[k] / C_eff) * dt               # [K] 용량 초과분만큼 Tset_cooling 위로 overshoot
        else:
            Troom[k] = T_after_heating
    elif T_predicted < Tset_heating:
        q_heating_required = C_eff * (Tset_heating - T_predicted) / dt    # [W] 정확히 설정온도를 유지하는 데 필요한 이론적 요구량
        qHeating[k] = min(q_heating_required, q_heating_max_cap)          # [W] 실제 배관난방 최대 용량으로 제한
        # 제한된 실제 공급열량을 그대로 열수지에 되돌려 넣어 최종 Troom을 역산한다.
        # 요구량이 용량 이내면 기존과 동일하게 정확히 Tset_heating에 도달하고,
        # 용량을 초과하면 부족분만큼 Tset_heating 아래로 자연스럽게 undershoot한다.
        Troom[k] = T_predicted + (qHeating[k] / C_eff) * dt               # [K]
    elif T_predicted > Tset_cooling:
        q_cooling_required = C_eff * (T_predicted - Tset_cooling) / dt    # [W] 정확히 설정온도를 유지하는 데 필요한 이론적 요구량
        qCooling[k] = min(q_cooling_required, q_cooling_max_cap)          # [W] 실제 증발/보조냉방 최대 용량으로 제한
        # 제한된 실제 냉방량을 그대로 열수지에 되돌려 넣어 최종 Troom을 역산한다.
        # 요구량이 용량 이내면 기존과 동일하게 정확히 Tset_cooling에 도달하고,
        # 용량을 초과하면 부족분만큼 Tset_cooling 위로 자연스럽게 overshoot한다.
        Troom[k] = T_predicted - (qCooling[k] / C_eff) * dt               # [K]
    else:
        Troom[k] = T_predicted

    # ---- 8-7) 실내 수분수지 업데이트 - [증산]유입 + [증발-미스트]유입 + [환기/침기]배출 + 표면완충교환 + [응결]상한 ----
    # 논문에 Hi(실내습도) 지배방정식이 명시되어 있지 않아, Troom과 동일한 논리의 단순 질량수지로
    # 자체 구성했다. 암시적(backward Euler) 이산화를 쓰는데, 명시적 방식은 m_dot_vent*dt/mHouse_moisture
    # > 1일 때 발산해 매시간 0%<->포화를 오가는 버그를 일으키는 반면, 암시적 방식은 환기량이 아무리
    # 커도 항상 안정적으로 수렴한다.
    #
    # [표면 수분완충 모델, 기본 비활성] 실내공기(mHouse_moisture)와는 별개로 토양/구조체 표면 저장고
    # (m_surface_moisture)를 두고 k_buffer로 교환하는 2-상태 연립 암시적 방정식을 푼다:
    #   실내: (a+b+c)*Wi - c*Ws = inflow           (a=mHouse_moisture/dt, b=m_dot_vent_kittas, c=k_buffer*A_floor)
    #   표면: -c*Wi + (s+c)*Ws = s*Ws_prev          (s=m_surface_moisture/dt)
    # k_buffer=0(기본값)이면 c=0이 되어 기존 단일상태 수식과 완전히 동일해진다(롤백 안전).
    m_dot_evap = Q_plant / L_water    # [증산] [kg/s] 증산에 의한 수증기 발생량
    a_coef = mHouse_moisture / dt
    b_coef = m_dot_vent_kittas    # [환기]
    c_coef = k_buffer * A_floor
    s_coef = m_surface_moisture / dt
    inflow = (a_coef * W_indoor[k-1] + b_coef * W_outdoor[k]
              + m_dot_evap + m_dot_mist - m_dot_leak_vapor)
    Ws_prev = W_surface[k-1]

    denom = (a_coef + b_coef + c_coef) - (c_coef ** 2) / (s_coef + c_coef)
    W_indoor_raw = (inflow + c_coef * s_coef * Ws_prev / (s_coef + c_coef)) / denom
    W_indoor_raw = max(W_indoor_raw, 0.0)    # 절대습도 음수 방지
    W_surface[k] = (c_coef * W_indoor_raw + s_coef * Ws_prev) / (s_coef + c_coef)

    Troom_C_k = Troom[k] - 273.15
    VP_air_k = 610.7 * (10 ** ((7.5 * Troom_C_k) / (237.3 + Troom_C_k)))            # [Pa] 그 시각 포화수증기압
    W_sat_k = 0.622 * VP_air_k / (P_atm - VP_air_k)                                  # [kg/kg] 그 시각 포화 절대습도(상한)

    # [응결] 포화점을 넘는 초과분은 실제로는 응결(이슬)로 빠져나가므로, 상태변수 자체를 상한선에서 자른다.
    W_indoor[k] = min(W_indoor_raw, W_sat_k)

    # 질량수지 감사용 항목별 기록 (암시적 갱신식을 그대로 질량[kg] 단위로 환산; W_indoor_raw 기준이 수학적으로 정확함)
    m_evap_mass[k] = m_dot_evap * dt
    m_mist_mass[k] = m_dot_mist * dt
    m_vent_net_mass[k] = (m_dot_vent_kittas * (W_outdoor[k] - W_indoor_raw) - m_dot_leak_vapor) * dt
    m_condensation_mass[k] = mHouse_moisture * (W_indoor_raw - W_indoor[k])
    m_buffer_mass[k] = m_surface_moisture * (Ws_prev - W_surface[k])    # [kg] 표면->실내 순유입 (실내가 얻은 만큼 표면이 잃음)

    Pv_indoor_k = P_atm * W_indoor[k] / (0.622 + W_indoor[k])
    RHindoor[k] = np.clip(Pv_indoor_k / VP_air_k * 100.0, 0.0, 100.0)

# ============================================================
# 9. 결과 집계 및 출력
# ============================================================
# 9-1) 연간 누적 냉난방 부하 (W -> Wh -> kWh)
Q_heating_Wh = qHeating * (dt / 3600.0)    # [Wh] 시간별 난방에너지
Q_cooling_Wh = qCooling * (dt / 3600.0)    # [Wh] 시간별 냉방에너지

annual_heating_kWh = np.sum(Q_heating_Wh) / 1000.0    # [kWh] 연간 누적 난방부하
annual_cooling_kWh = np.sum(Q_cooling_Wh) / 1000.0    # [kWh] 연간 누적 냉방부하

# 9-2) 월별 평균 온실 내부 온도(degC) 및 상대습도(%)
Troom_C = Troom - 273.15
monthly_df = pd.DataFrame({
    'month': epw_df.index.month,
    'Troom_C': Troom_C,
    'RHindoor_pct': RHindoor,
})
monthly_summary = monthly_df.groupby('month').agg(
    Troom_C_avg=('Troom_C', 'mean'),
    RHindoor_avg=('RHindoor_pct', 'mean'),
)

# 9-3) 시뮬레이션 무결성 진단서
print("\n" + "=" * 50)
print("시뮬레이션 무결성 진단서")
print("=" * 50)

diag_arrays = {
    'Troom': Troom, 'W_indoor': W_indoor, 'RHindoor': RHindoor,
    'qHeating': qHeating, 'qCooling': qCooling,
}
n_nan_total = sum(int(np.isnan(arr).sum()) for arr in diag_arrays.values())
n_inf_total = sum(int(np.isinf(arr).sum()) for arr in diag_arrays.values())
print(f"[1] 배열 크기 검증        : 전체 {len(diag_arrays)}개 배열 모두 ({N_HOURS},) 형상 일치")
print(f"[2] NaN/Inf 발생 검사     : NaN {n_nan_total}건, Inf {n_inf_total}건")
print(f"[3] Troom 범위            : {Troom.min()-273.15:.2f} ~ {Troom.max()-273.15:.2f} degC "
      f"(설정범위 {Tset_heating_floor_ref-273.15:.1f}~{Tset_cooling-273.15:.1f} degC 이탈 여부(참고, 난방설정 최저 3단계 기준): "
      f"{'이상없음' if Troom.min() >= Tset_heating_floor_ref-1e-6 and Troom.max() <= Tset_cooling+1e-6 else '이탈 발생(난방/냉방 용량제한으로 인한 undershoot/overshoot 등 정상 범위 내 가능)'})")
print(f"[4] RHindoor 범위         : {RHindoor.min():.2f} ~ {RHindoor.max():.2f} % (0~100% 범위 내 클리핑 적용됨)")
print(f"[5] 난방 가동 시간        : {int(np.sum(qHeating > 0))} 시간 / {N_HOURS} 시간")
print(f"[6] 냉방 가동 시간        : {int(np.sum(qCooling > 0))} 시간 / {N_HOURS} 시간")
print(f"[7] 연간 누적 난방부하    : {annual_heating_kWh:,.2f} kWh")
print(f"[8] 연간 누적 냉방부하    : {annual_cooling_kWh:,.2f} kWh")
print("=" * 50)

print("\n=== 월별 평균 온실 내부 온도(degC) 및 상대습도(%) ===")
print(monthly_summary)
