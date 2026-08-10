## 온실 냉난방 시뮬레이션 HTTP API 서버.
##
## 프론트엔드와 모델링 코드(simulate.py, Gimje_EPW_preprocess.py) 사이의 경계선. 프론트엔드는
## 이 파일이 정의하는 요청/응답 스키마(Pydantic 모델)만 알면 되고, simulate.py나 물리 엔진
## 내부는 전혀 몰라도 된다 - 모델을 계속 수정해도 이 계약(필드 이름/타입)만 유지되면 프론트엔드
## 코드는 안 깨진다.
##
## 로컬 실행: (sfes conda 환경에서)
##   uvicorn api_server:app --reload --port 8000
## 실행 후:
##   http://localhost:8000/docs       <- 대화형 API 문서(Swagger UI)
##   http://localhost:8000/openapi.json  <- OpenAPI 스펙(프론트엔드 코드생성용)
##
## 아직 Railway 등에 배포는 안 했다 - 로컬 실행 + 스펙 파일 전달까지만 지원한다.

import calendar
import logging
import subprocess
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, model_validator

from simulate import (
    run_simulation, REGION_TMY_MAP, FILM_TYPE_TABLE,
    DEFAULT_KEROSENE_PRICE_WON_PER_L, DEFAULT_BOILER_EFFICIENCY,
    ELECTRIC_SYSTEM_COP,
)

logger = logging.getLogger("api_server")

# /api/v1/simulate 안전장치 - 계산이 이 시간을 넘기면 504로 끊는다(무한루프/솔버 미수렴 대비).
# 실측 결과 정상 케이스도 5~7초, 서버가 콜드 스타트인 첫 호출은 10초를 넘기기도 해서(서브프로세스
# 기동 + pandas/numpy/CoolProp import + OneDrive 동기화 폴더 디스크 지연 등) 요청 스펙대로 10초로
# 걸면 정상 요청까지 504로 끊길 수 있다. 진짜 무한루프/미수렴만 잡히도록 여유를 크게 둔다.
SIMULATION_TIMEOUT_SECONDS = 25.0

app = FastAPI(
    title="온실 냉난방 시뮬레이션 API",
    description="지역 TMY 기후 + 온실 규격/설비로 연간 냉난방부하를 추산한다. 토마토(촉성재배) 전용.",
    version="1.0.0",
)

# 개발 단계라 전체 허용 - 실제 배포 시엔 프론트엔드 도메인만 명시적으로 넣을 것.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    """입력값이 필드 범위(a_floor, span_width, shading_rate 등)나 모델 검증(h_ridge>h_eave,
    정식일 유효성)을 벗어나면 FastAPI 기본값인 422 대신, 문서화된 계약({"detail": "..."})과
    ValueError 기반 400 응답에 맞춰 통일된 400을 반환한다."""
    first = exc.errors()[0]
    loc = " -> ".join(str(x) for x in first["loc"] if x != "body")
    return JSONResponse(status_code=400, content={"detail": f"입력값 오류 ({loc}): {first['msg']}"})


# ============================================================
# 요청/응답 스키마 - 이게 프론트엔드와의 계약이다.
# ============================================================
class SimulationRequest(BaseModel):
    region: str = Field(..., description="지역명. /api/v1/options의 regions 목록 중 하나.", examples=["군산"])
    a_floor: float = Field(918.3, ge=50.0, le=10000.0, description="[m2] 재배(바닥)면적 (50~10,000)")
    span_width: float = Field(7.0, ge=3.0, le=20.0, description="[m] 개별 스팬(동) 폭 (3~20)")
    n_span: int = Field(5, ge=1, description="연동 동수")
    h_eave: float = Field(3.0, gt=0, description="[m] 측고")
    h_ridge: float = Field(5.0, gt=0, description="[m] 동고 (측고보다 커야 함)")
    film_type: str = Field("PO필름(0.15)", description="피복재 종류. /api/v1/options의 film_types 목록 중 하나.")
    ir_treated: bool = Field(True, description="적외선(IR) 차단 처리 필름 여부. 유리/불소필름/PC/PET은 반드시 false.")
    heating_capacity_w_per_m2: float = Field(200.0, gt=0, description="[W/m2] 난방설비 최대 방열용량")
    has_shading_screen: bool = Field(True, description="차광막 유무")
    shading_rate: float = Field(0.5, ge=0, le=1, description="차광막 가동 시 차단율 (0~1)")
    greenhouse_axis_deg: float = Field(0.0, ge=0, lt=360, description="[deg] 온실 장축 방위각 (0=남북축)")
    transplant_month: int = Field(1, ge=1, le=12, description="정식(모종 심는 날) 월. 기본값 1월=기존과 동일(회전 없음).")
    transplant_day: int = Field(1, ge=1, le=31, description="정식 일. 예: 촉성재배 토마토는 보통 8~9월.")
    kerosene_price_won_per_l: float = Field(
        DEFAULT_KEROSENE_PRICE_WON_PER_L, ge=100.0,
        description="[원/L] 등유 단가 - 시장가격 근사 기본값. 실제 시세로 바꿔서 보내는 걸 권장. (100원 이상)")
    boiler_efficiency: float = Field(DEFAULT_BOILER_EFFICIENCY, ge=0.1, le=1.0, description="[0.1~1.0] 등유보일러 열효율")
    electric_system_type: str = Field(
        "resistive",
        description="'resistive'(저항식 히터) 또는 'heat_pump'(히트펌프). "
                     "전기 단가는 입력받지 않음 - 농사용전력(을) 고압A,B 고시 요금제를 계절별로 자동 적용함.")
    electric_cop: Optional[float] = Field(None, gt=0, description="직접 지정 시 electric_system_type의 기본 COP 대신 사용")
    include_hourly: bool = Field(False, description="true면 8760시간 전체 시간별 데이터도 응답에 포함(응답이 커짐)")

    @model_validator(mode="after")
    def _check_h_ridge_above_h_eave(self):
        if self.h_ridge <= self.h_eave:
            raise ValueError(f"h_ridge({self.h_ridge})는 h_eave({self.h_eave})보다 커야 합니다.")
        return self

    @model_validator(mode="after")
    def _check_transplant_date_exists(self):
        # 2023=평년 기준 일수(윤년 2/29는 TMY 기후데이터 성격상 애초에 대상 아님) - simulate.run_simulation()의
        # 검증과 동일 기준. 여기서 먼저 걸러내면 서브프로세스를 띄우기 전에 400으로 즉시 응답할 수 있다.
        days_in_month = calendar.monthrange(2023, self.transplant_month)[1]
        if not (1 <= self.transplant_day <= days_in_month):
            raise ValueError(f"transplant_day({self.transplant_day})가 {self.transplant_month}월 범위를 벗어났습니다.")
        return self


class MonthlyLoad(BaseModel):
    month: int
    heating_kwh: float
    cooling_kwh: float
    heating_kwh_per_m2: float
    cooling_kwh_per_m2: float
    cultivation_year_offset: int = Field(
        description="0=정식한 해에 속한 달, 1=해를 넘겨 다음 해로 이어진 달. "
                     "배열은 이미 정식월부터 시작하는 재배 순서로 정렬되어 있음.")


class HourlyPoint(BaseModel):
    datetime: str
    troom_c: float
    rh_indoor_pct: float
    q_heating_w: float
    q_cooling_w: float


class HeatingCost(BaseModel):
    kerosene_liters: float
    kerosene_cost_won: float
    electricity_kwh: float
    electricity_usage_cost_won: float = Field(description="전력량요금 (계절별 단가 x 월별 사용량 합산)")
    electricity_base_charge_won: float = Field(description="기본요금 (계약전력 x 원/kW x 12개월)")
    electricity_cost_won: float = Field(description="전기 총비용 (usage + base). 총액만 필요하면 이 필드만 쓰면 됨.")
    assumptions: dict


class HeatLossBreakdown(BaseModel):
    """연간 열손실 경로별 크기(kWh) - 실제로 손실로 작용한 시간대만 합산한 값이라, 넷 다 더해도
    annual_heating_kwh와는 일치하지 않는다(태양광/작물 열취득 등 이득 항목은 빠져있고, 손실 방향인
    시간만 골라 더했기 때문) - 서로 간의 상대적 비중(파이/도넛차트)을 보는 용도로만 쓸 것."""
    conduction: float = Field(description="[kWh/년] 피복재 전도 손실")
    radiation: float = Field(description="[kWh/년] 장파복사(하늘로) 손실")
    ground: float = Field(description="[kWh/년] 지중으로의 열손실")
    ventilation: float = Field(description="[kWh/년] 환기+침기 현열 손실")


class SimulationResponse(BaseModel):
    annual_heating_kwh: float
    annual_cooling_kwh: float
    annual_heating_kwh_per_m2: float
    annual_cooling_kwh_per_m2: float
    peak_heating_kw: float = Field(description="연중 순간 최대 난방부하 [kW] - 난방설비 용량 산정 참고용")
    peak_cooling_kw: float = Field(description="연중 순간 최대 냉방부하 [kW] - 냉방설비 용량 산정 참고용")
    monthly: list[MonthlyLoad]
    a_floor: float
    a_cover: float
    volume_house: float
    crop_type: str
    troom_min_c: float
    troom_max_c: float
    lat: Optional[float] = None
    lon: Optional[float] = None
    heating_cost: HeatingCost
    heat_loss_breakdown_kwh: HeatLossBreakdown
    resolved_config: dict
    hourly: Optional[list[HourlyPoint]] = None


class OptionsResponse(BaseModel):
    regions: list[str]
    film_types: list[str]
    electric_system_types: list[str]


class ErrorResponse(BaseModel):
    detail: str


# ============================================================
# 엔드포인트
# ============================================================
@app.get("/api/v1/options", response_model=OptionsResponse)
def get_options():
    """드롭다운 채우는 용도 - 지역/피복재 목록. 작물종은 토마토 전용이라 선택지가 없음."""
    return OptionsResponse(
        regions=sorted(REGION_TMY_MAP),
        film_types=list(FILM_TYPE_TABLE),
        electric_system_types=list(ELECTRIC_SYSTEM_COP),
    )


@app.post("/api/v1/simulate", response_model=SimulationResponse, responses={400: {"model": ErrorResponse}})
def simulate(req: SimulationRequest):
    """온실 규격/설비/지역을 넣으면 연간 냉난방부하를 계산한다. 3~5초 정도 걸린다."""
    try:
        result = run_simulation(
            region=req.region,
            a_floor=req.a_floor,
            span_width=req.span_width,
            n_span=req.n_span,
            h_eave=req.h_eave,
            h_ridge=req.h_ridge,
            film_type=req.film_type,
            ir_treated=req.ir_treated,
            heating_capacity_w_per_m2=req.heating_capacity_w_per_m2,
            has_shading_screen=req.has_shading_screen,
            shading_rate=req.shading_rate,
            greenhouse_axis_deg=req.greenhouse_axis_deg,
            transplant_month=req.transplant_month,
            transplant_day=req.transplant_day,
            kerosene_price_won_per_l=req.kerosene_price_won_per_l,
            boiler_efficiency=req.boiler_efficiency,
            electric_system_type=req.electric_system_type,
            electric_cop=req.electric_cop,
            timeout=SIMULATION_TIMEOUT_SECONDS,
        )
    except ValueError as e:
        # 알 수 없는 지역/피복재 등 - run_simulation 자체 입력 검증(Pydantic 필드 범위 밖의 것들)
        raise HTTPException(status_code=400, detail=str(e))
    except subprocess.TimeoutExpired:
        logger.warning("시뮬레이션 타임아웃 (%.0f초 초과): region=%s", SIMULATION_TIMEOUT_SECONDS, req.region)
        raise HTTPException(
            status_code=504,
            detail=f"시뮬레이션 연산이 제한 시간({SIMULATION_TIMEOUT_SECONDS:.0f}초)을 초과했습니다. 잠시 후 다시 시도해 주세요.",
        )
    except Exception:
        # RuntimeError(워커 프로세스 비정상 종료), CoolProp 미수렴, ZeroDivisionError 등 예상치 못한
        # 내부 에러 전부 여기서 잡는다 - 원인은 서버 로그에만 남기고, 클라이언트에는 스택트레이스
        # 대신 사용자 친화적 메시지만 노출한다(내부 구현 정보 노출 방지).
        logger.exception("시뮬레이션 계산 중 예외 발생: region=%s", req.region)
        raise HTTPException(
            status_code=500,
            detail="온실 물리 수식 계산 중 오류가 발생했습니다. 입력하신 규격 및 설비 파라미터 수치를 다시 확인해 주세요.",
        )

    monthly = [
        MonthlyLoad(
            month=int(m),
            heating_kwh=float(row['heating_kWh']),
            cooling_kwh=float(row['cooling_kWh']),
            heating_kwh_per_m2=float(row['heating_kWh_per_m2']),
            cooling_kwh_per_m2=float(row['cooling_kWh_per_m2']),
            cultivation_year_offset=int(row['cultivation_year_offset']),
        )
        for m, row in result.monthly.iterrows()
    ]

    hourly = None
    if req.include_hourly:
        hourly = [
            HourlyPoint(
                datetime=str(idx),
                troom_c=float(row['Troom']),
                rh_indoor_pct=float(row['RHindoor']),
                q_heating_w=float(row['qHeating']),
                q_cooling_w=float(row['qCooling']),
            )
            for idx, row in result.hourly.iterrows()
        ]

    return SimulationResponse(
        annual_heating_kwh=result.annual_heating_kwh,
        annual_cooling_kwh=result.annual_cooling_kwh,
        annual_heating_kwh_per_m2=result.annual_heating_kwh / result.a_floor,
        annual_cooling_kwh_per_m2=result.annual_cooling_kwh / result.a_floor,
        peak_heating_kw=result.peak_heating_kw,
        peak_cooling_kw=result.peak_cooling_kw,
        monthly=monthly,
        a_floor=result.a_floor,
        a_cover=result.a_cover,
        volume_house=result.volume_house,
        crop_type=result.crop_type,
        troom_min_c=result.troom_min_c,
        troom_max_c=result.troom_max_c,
        lat=result.lat,
        lon=result.lon,
        heating_cost=HeatingCost(
            kerosene_liters=result.heating_cost.kerosene_liters,
            kerosene_cost_won=result.heating_cost.kerosene_cost_won,
            electricity_kwh=result.heating_cost.electricity_kwh,
            electricity_usage_cost_won=result.heating_cost.electricity_usage_cost_won,
            electricity_base_charge_won=result.heating_cost.electricity_base_charge_won,
            electricity_cost_won=result.heating_cost.electricity_cost_won,
            assumptions=result.heating_cost.assumptions,
        ),
        heat_loss_breakdown_kwh=HeatLossBreakdown(**result.heat_loss_breakdown_kwh),
        resolved_config=result.resolved_config,
        hourly=hourly,
    )


@app.get("/health")
def health():
    return {"status": "ok"}
