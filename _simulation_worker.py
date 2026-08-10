## simulate.py의 run_simulation()이 서브프로세스로 호출하는 워커.
## 엔진(Gimje_EPW_preprocess.py)을 그대로 import해 8760시간 시뮬레이션을 1회 실행하고,
## - 전체 시간별 결과(Troom/RHindoor/qHeating/qCooling)는 SIM_RESULT_CSV 경로에 저장하고
## - 연간 요약 통계는 RESULT_JSON: 접두사로 stdout에 1줄 출력한다.
## 호출자(run_simulation)가 매 호출마다 서로 다른 임시 CSV 경로를 지정해 동시 호출 간 충돌을 막는다.

import os
import sys
import json

import numpy as np
import Gimje_EPW_preprocess as engine

result_csv = os.environ['SIM_RESULT_CSV']

output_df = engine.pd.DataFrame({
    'datetime': engine.epw_df.index,
    'Troom': engine.Troom - 273.15,
    'RHindoor': engine.RHindoor,
    'qHeating': engine.qHeating,
    'qCooling': engine.qCooling,
})
output_df.to_csv(result_csv, index=False, encoding='utf-8-sig')

dt_h = engine.dt / 3600.0
annual_heating_kwh = float((engine.qHeating * dt_h / 1000.0).sum())
annual_cooling_kwh = float((engine.qCooling * dt_h / 1000.0).sum())

# ---- 열손실 구성비 (대시보드 Heat Loss Breakdown 차트용) ----
# Gimje_EPW_preprocess.py의 *_audit 배열(순수 기록용, Q_net 계산엔 관여 안 함)에서 "실제로 손실로
# 작용한 시간(부호가 손실 방향인 시간)"만 골라 연간 kWh로 환산한다. 예를 들어 Q_ground는 겨울철엔
# 대개 지중에서 실내로 열이 들어오는 방향(이득)이라, 그 시간은 손실 집계에서 제외하고 실제로
# 지중으로 열을 빼앗기는(손실) 시간만 합산한다 - 순수 손실 경로별 비중을 보여주기 위함이다.
cond_loss_kwh = float(np.clip(engine.Q_cond_audit, 0, None).sum() * dt_h / 1000.0)
long_loss_kwh = float(np.clip(engine.Q_long_audit, 0, None).sum() * dt_h / 1000.0)
# 지중손실은 바닥 전체면적 기준(Q_ground_audit) 대신 둘레(perimeter) 기준(Q_ground_perimeter_audit)을
# 쓴다 - 문헌상 무단열 온실 지중손실이 전체 부하의 3~8% 수준인데 바닥 전체면적 기준으로 계산하면
# 그보다 훨씬 크게(약 25~30%) 나와서, 더 현실적인 근사치로 대체함(Gimje_EPW_preprocess.py 상단
# GROUND_LOSS_EDGE_WIDTH_M 주석 참조). Q_net/Troom/qHeating 등 검증된 계산 자체는 변경 없음 -
# 이건 어디까지나 대시보드 표시용 감사(audit) 수치만 교체하는 것이다.
ground_loss_kwh = float(np.clip(-engine.Q_ground_perimeter_audit, 0, None).sum() * dt_h / 1000.0)
vent_loss_kwh = float(np.clip(engine.Q_vent_audit, 0, None).sum() * dt_h / 1000.0)

summary = {
    'result_csv': result_csv,
    'n_hours': int(engine.N_HOURS),
    'A_floor': float(engine.A_floor),
    'A_cover': float(engine.A_cover),
    'volumeHouse': float(engine.volumeHouse),
    'crop_type': engine.CROP_TYPE,
    'annual_heating_kwh': annual_heating_kwh,
    'annual_cooling_kwh': annual_cooling_kwh,
    'annual_heating_kwh_per_m2': annual_heating_kwh / engine.A_floor,
    'annual_cooling_kwh_per_m2': annual_cooling_kwh / engine.A_floor,
    'peak_heating_kw': float(engine.qHeating.max()) / 1000.0,
    'peak_cooling_kw': float(engine.qCooling.max()) / 1000.0,
    'heat_loss_breakdown_kwh': {
        'conduction': cond_loss_kwh,
        'radiation': long_loss_kwh,
        'ground': ground_loss_kwh,
        'ventilation': vent_loss_kwh,
    },
    'troom_min_c': float((engine.Troom - 273.15).min()),
    'troom_max_c': float((engine.Troom - 273.15).max()),
    'lat': engine.epw_meta.get('latitude') if hasattr(engine, 'epw_meta') else None,
    'lon': engine.epw_meta.get('longitude') if hasattr(engine, 'epw_meta') else None,
}
print("RESULT_JSON:" + json.dumps(summary, ensure_ascii=False))
