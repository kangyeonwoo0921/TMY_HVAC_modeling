/* API_BASE is defined as a global in a small inline <script> in index.html,
   sourced from the Django API_BASE_URL setting so it can be swapped per-deploy. */

/* ============ Error Boundary ============
   API 실패는 각 호출부의 try/catch(runSimulation 등)에서 폼 상단 배너로 처리하지만,
   그 외에 예상 못한 JS 런타임 에러(3D 뷰어 렌더링 중 예외 등)가 나면 아무 안내 없이
   화면이 멈추거나 깨질 수 있다 - 그런 경우를 토스트 팝업으로 잡아서 최소한 사용자에게
   "뭔가 실패했다"는 신호는 주고, 나머지 대시보드는 계속 쓸 수 있게 한다. */
function showToast(message){
  const stack = document.getElementById('toast-stack');
  if(!stack) return;
  const toast = document.createElement('div');
  toast.className = 'toast';
  toast.textContent = message;
  stack.appendChild(toast);
  setTimeout(()=> toast.remove(), 6000);
}
window.addEventListener('error', ()=>{
  showToast(t('unexpectedErr'));
});
window.addEventListener('unhandledrejection', ()=>{
  showToast(t('requestErr'));
});

const el = id => document.getElementById(id);

/* ============ i18n ============
   data-i18n="key"가 붙은 요소는 textContent를 통째로 교체한다. 차트/KPI처럼 서버 응답 값과
   섞여 동적으로 그려지는 부분은 별도로 t()를 호출해 다시 그린다(마지막 결과를 lastResult에
   저장해뒀다가 언어 전환 시 재호출 없이 즉시 다시 렌더링). */
const I18N = {
  ko: {
    pageTitle: '온실 냉난방 부하 시뮬레이션',
    sectionRegion: '지역 · 작물',
    cropFixedNote: '재배작물 토마토 고정',
    provinceLabel: '도 / 광역시',
    cityLabel: '시 / 군',
    offlineNote: '(오프라인 예시)',
    sectionGeometry: '온실 규격',
    aFloor: '재배(바닥)면적',
    aFloorError: '0보다 커야 합니다.',
    spanWidth: '스팬 폭',
    nSpan: '연동 동수',
    hEave: '측고 (h_eave)',
    hRidge: '동고 (h_ridge)',
    ridgeError: '동고는 측고보다 커야 합니다.',
    axis: '장축 방위각',
    axisNorthSouth: '(남북축)',
    sectionCover: '피복 · 설비',
    film: '피복재',
    irTreated: '적외선(IR) 차단 필름',
    heatingCap: '난방설비 최대 방열용량',
    shadingOn: '차광막 설치',
    shadingRate: '차광막 차단율',
    sectionSchedule: '재배 시작일',
    transplantMonth: '정식월',
    transplantDay: '정식일',
    dayError: '해당 월에 없는 날짜입니다.',
    transplantHint: '촉성재배 토마토는 보통 8~9월에 정식합니다. 겨울철(난방부하 최대 시기) 캐노피 상태 계산에 반영되는 값입니다.',
    sectionCost: '비용 계산 조건',
    kerosenePrice: '등유 단가',
    keroseneUnit: '원/L, 실시간 시세로 조정 가능',
    boilerEff: '보일러 열효율',
    electricSystem: '난방 전기설비 방식',
    resistive: '저항식 히터',
    heatPump: '히트펌프',
    electricHint: '전기 단가는 입력하지 않습니다 — 농사용전력(을) 고압A,B 한전 고시 요금제가 계절별로 자동 적용됩니다.',
    runBtn: '예측 실행 →',
    runBtnLoading: '계산 중 (3~5초)…',
    viewerHint: '드래그 = 회전 · 스크롤 = 확대/축소',
    viewerSpan: 'span × n',
    viewerEaveRidge: 'eave / ridge',
    viewerLength: 'length (calc)',
    loadKpiTitle: '냉난방 부하',
    costKpiTitle: '난방연료 비용 비교',
    heatingLabel: '연간 난방부하',
    coolingLabel: '연간 냉방부하',
    peakHeatingLabel: '최대 난방 피크',
    peakCoolingLabel: '최대 냉방 피크',
    peakSub: '설비 용량 산정 참고용',
    keroseneLabel: '등유로 충당 시',
    electricLabel: '전기로 충당 시',
    perM2: 'm²당',
    won10k: '만원/년',
    keroseneUsedTpl: '등유 {n} L 사용',
    electricSubTpl: '사용요금 {a}만원 · 기본요금 {b}만원',
    statusIdle: '대기',
    statusComputing: '계산 중',
    statusDone: '완료',
    statusError: '오류',
    summaryIdle: '예측하기 실행 전 — 좌측 입력값을 채우고 실행하면 결과가 표시된다.',
    summaryComputing: '지역 기상데이터 기반 연간 부하 계산 중입니다.',
    summaryDoneTpl: '{crop} · {region} 기준 연간 예측 결과.',
    summaryErr: '계산 실패 — 서버 연결을 확인하고 다시 시도하세요.',
    chartHeatingLegend: '난방 kWh',
    chartCoolingLegend: '냉방 kWh',
    chartEmpty: '월별 부하 데이터 없음',
    monthNames: ['1월','2월','3월','4월','5월','6월','7월','8월','9월','10월','11월','12월'],
    reqFailedPrefix: '요청 실패: ',
    serverCheckSuffix: ' — 로컬 서버가 실행 중인지 확인하세요.',
    timeoutMsg: '서버 응답이 지연되고 있습니다. 잠시 후 다시 시도해 주세요.',
    unexpectedErr: '예상치 못한 오류가 발생했습니다. 화면을 새로고침해도 문제가 계속되면 관리자에게 알려주세요.',
    requestErr: '요청 처리 중 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.',
  },
  en: {
    pageTitle: 'Greenhouse Heating & Cooling Load Simulator',
    sectionRegion: 'Region & Crop',
    cropFixedNote: 'Crop fixed to Tomato',
    provinceLabel: 'Province',
    cityLabel: 'City',
    offlineNote: '(offline sample)',
    sectionGeometry: 'Greenhouse Dimensions',
    aFloor: 'Cultivation Area',
    aFloorError: 'Must be greater than 0.',
    spanWidth: 'Span Width',
    nSpan: 'Number of Spans',
    hEave: 'Eave Height (h_eave)',
    hRidge: 'Ridge Height (h_ridge)',
    ridgeError: 'Ridge height must exceed eave height.',
    axis: 'Long-axis Orientation',
    axisNorthSouth: '(N–S axis)',
    sectionCover: 'Covering & Equipment',
    film: 'Covering Material',
    irTreated: 'IR-blocking Film',
    heatingCap: 'Max Heating Capacity',
    shadingOn: 'Shading Screen',
    shadingRate: 'Shading Rate',
    sectionSchedule: 'Planting Schedule',
    transplantMonth: 'Transplant Month',
    transplantDay: 'Transplant Day',
    dayError: "This day doesn't exist in the selected month.",
    transplantHint: 'Forcing-culture tomatoes are typically transplanted in Aug–Sep. This date shapes the canopy state used during the peak winter heating months.',
    sectionCost: 'Cost Assumptions',
    kerosenePrice: 'Kerosene Price',
    keroseneUnit: 'KRW/L — adjust to current market price',
    boilerEff: 'Boiler Efficiency',
    electricSystem: 'Electric Heating System',
    resistive: 'Resistive Heater',
    heatPump: 'Heat Pump',
    electricHint: 'No electricity rate input needed — the seasonal KEPCO agricultural (Type-B, high-voltage A/B) tariff is applied automatically.',
    runBtn: 'Run Forecast →',
    runBtnLoading: 'Calculating (3–5s)…',
    viewerHint: 'Drag to rotate · Scroll to zoom',
    viewerSpan: 'Span × count',
    viewerEaveRidge: 'Eave / ridge',
    viewerLength: 'Length (calc.)',
    loadKpiTitle: 'Heating & Cooling Load',
    costKpiTitle: 'Fuel Cost Comparison',
    heatingLabel: 'Annual Heating Load',
    coolingLabel: 'Annual Cooling Load',
    peakHeatingLabel: 'Peak Heating Load',
    peakCoolingLabel: 'Peak Cooling Load',
    peakSub: 'For equipment sizing reference',
    keroseneLabel: 'If Fueled by Kerosene',
    electricLabel: 'If Powered by Electricity',
    perM2: 'per m²',
    won10k: '10k KRW/yr',
    keroseneUsedTpl: '{n} L of kerosene used',
    electricSubTpl: 'Usage {a} · Base {b} (10k KRW)',
    statusIdle: 'Idle',
    statusComputing: 'Computing',
    statusDone: 'Done',
    statusError: 'Error',
    summaryIdle: 'Before running — fill in the inputs on the left and run the forecast.',
    summaryComputing: 'Calculating annual load from regional weather data…',
    summaryDoneTpl: '{crop} · Annual forecast for {region}.',
    summaryErr: 'Calculation failed — check the server connection and try again.',
    chartHeatingLegend: 'Heating kWh',
    chartCoolingLegend: 'Cooling kWh',
    chartEmpty: 'No monthly load data',
    monthNames: ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'],
    reqFailedPrefix: 'Request failed: ',
    serverCheckSuffix: ' — check that the local server is running.',
    timeoutMsg: 'The server is taking too long to respond. Please try again shortly.',
    unexpectedErr: "An unexpected error occurred. If reloading doesn't help, please contact the administrator.",
    requestErr: 'Something went wrong while processing the request. Please try again shortly.',
  },
  ja: {
    pageTitle: '温室冷暖房負荷シミュレーション',
    sectionRegion: '地域・作物',
    cropFixedNote: '栽培作物はトマトに固定',
    provinceLabel: '都道府県',
    cityLabel: '市 / 郡',
    offlineNote: '(オフラインサンプル)',
    sectionGeometry: '温室規格',
    aFloor: '栽培(床)面積',
    aFloorError: '0より大きい値にしてください。',
    spanWidth: 'スパン幅',
    nSpan: '連棟数',
    hEave: '軒高 (h_eave)',
    hRidge: '棟高 (h_ridge)',
    ridgeError: '棟高は軒高より大きくする必要があります。',
    axis: '長軸方位角',
    axisNorthSouth: '(南北軸)',
    sectionCover: '被覆・設備',
    film: '被覆材',
    irTreated: '赤外線(IR)カットフィルム',
    heatingCap: '暖房設備最大放熱容量',
    shadingOn: '遮光カーテン設置',
    shadingRate: '遮光率',
    sectionSchedule: '定植日',
    transplantMonth: '定植月',
    transplantDay: '定植日',
    dayError: 'その月に存在しない日付です。',
    transplantHint: '促成栽培トマトは通常8〜9月に定植します。冬季(暖房負荷が最大となる時期)のキャノピー状態計算に反映される値です。',
    sectionCost: '費用計算条件',
    kerosenePrice: '灯油単価',
    keroseneUnit: '円/L、リアルタイム相場に合わせて調整可能',
    boilerEff: 'ボイラー熱効率',
    electricSystem: '暖房電気設備方式',
    resistive: '抵抗式ヒーター',
    heatPump: 'ヒートポンプ',
    electricHint: '電気単価は入力不要です — 農業用電力(乙)高圧A・B韓国電力公示料金が季節別に自動適用されます。',
    runBtn: '予測実行 →',
    runBtnLoading: '計算中 (3〜5秒)…',
    viewerHint: 'ドラッグ = 回転・スクロール = ズーム',
    viewerSpan: 'スパン × 棟数',
    viewerEaveRidge: '軒高 / 棟高',
    viewerLength: '長さ(計算値)',
    loadKpiTitle: '冷暖房負荷',
    costKpiTitle: '暖房燃料コスト比較',
    heatingLabel: '年間暖房負荷',
    coolingLabel: '年間冷房負荷',
    peakHeatingLabel: '最大暖房ピーク',
    peakCoolingLabel: '最大冷房ピーク',
    peakSub: '設備容量算定の参考用',
    keroseneLabel: '灯油で賄う場合',
    electricLabel: '電気で賄う場合',
    perM2: 'm²あたり',
    won10k: '万ウォン/年',
    keroseneUsedTpl: '灯油 {n} L 使用',
    electricSubTpl: '使用料金 {a}万ウォン・基本料金 {b}万ウォン',
    statusIdle: '待機',
    statusComputing: '計算中',
    statusDone: '完了',
    statusError: 'エラー',
    summaryIdle: '予測実行前 — 左側の入力値を入力して実行すると結果が表示されます。',
    summaryComputing: '地域気象データに基づき年間負荷を計算しています。',
    summaryDoneTpl: '{crop} ・ {region} 基準の年間予測結果。',
    summaryErr: '計算失敗 — サーバー接続を確認して再度お試しください。',
    chartHeatingLegend: '暖房 kWh',
    chartCoolingLegend: '冷房 kWh',
    chartEmpty: '月別負荷データなし',
    monthNames: ['1月','2月','3月','4月','5月','6月','7月','8月','9月','10月','11月','12月'],
    reqFailedPrefix: 'リクエスト失敗: ',
    serverCheckSuffix: ' — ローカルサーバーが起動しているか確認してください。',
    timeoutMsg: 'サーバーの応答に時間がかかっています。しばらくしてから再度お試しください。',
    unexpectedErr: '予期しないエラーが発生しました。再読み込みしても問題が続く場合は管理者にご連絡ください。',
    requestErr: 'リクエスト処理中にエラーが発生しました。しばらくしてから再度お試しください。',
  },
};

let currentLang = localStorage.getItem('gh-dash-lang') || 'ko';
function t(key){ return (I18N[currentLang] && I18N[currentLang][key]) ?? (I18N.ko[key] ?? key); }
function fillTpl(tpl, values){
  return tpl.replace(/\{(\w+)\}/g, (_, k)=> (values[k] ?? ''));
}

let lastResult = null;        // 마지막 성공 결과(언어 전환 시 재호출 없이 다시 그리기 위해 보관)

function applyStaticI18n(){
  document.documentElement.lang = currentLang;
  document.querySelectorAll('[data-i18n]').forEach(node=>{
    const key = node.getAttribute('data-i18n');
    node.textContent = t(key);
  });
  relabelSelectOptions(el('f-province'), PROVINCE_LABELS());
  relabelSelectOptions(el('f-region'), CITY_LABELS());
  relabelSelectOptions(el('f-film'), FILM_LABELS());

  // 로딩 중이 아닐 때만 실행 버튼 라벨을 갱신 (계산 중엔 runBtnLoading 문구를 유지해야 함)
  if(!isSimulating){ el('btn-simulate-label').textContent = t('runBtn'); }

  el('axis-unit').textContent = `${el('f-axis').value}° ${el('f-axis').value=='0'?t('axisNorthSouth'):''}`;
  el('shading-unit').textContent = `${el('f-shading_rate').value}%`;
  el('boiler-eff-unit').textContent = `${el('f-boiler_eff').value}%`;

  updateViewerReadoutLabels();
  renderChart(lastResult ? lastResult.monthly : null);
  if(lastResult){
    applyResult(lastResult, true);
  } else {
    el('summary-desc').textContent = t('summaryIdle');
  }
  setStatus(el('summary-status').dataset.state || 'idle');
}

function relabelSelectOptions(select, labelMap){
  // labelMap이 null(한국어 모드)이어도 함수를 끝까지 실행해서 각 옵션을 "원래 값(한국어)"으로
  // 되돌려야 한다 - 예전엔 labelMap이 없으면 그냥 return해버려서, 영어로 전환했다가 다시
  // 한국어로 돌아올 때 도/필름 드롭다운 옵션 글자가 영어로 남아있는 버그가 있었다.
  if(!select) return;
  Array.from(select.options).forEach(o=>{
    o.textContent = (labelMap && labelMap[o.value]) || o.value;
  });
}

function setLanguage(lang){
  currentLang = lang;
  localStorage.setItem('gh-dash-lang', lang);
  document.querySelectorAll('.lang-btn').forEach(b=>{
    b.classList.toggle('is-active', b.dataset.lang === lang);
  });
  applyStaticI18n();
}

el('lang-toggle').addEventListener('click', e=>{
  const btn = e.target.closest('.lang-btn');
  if(!btn) return;
  setLanguage(btn.dataset.lang);
});

/* ============ 지역 2단계(도 -> 시/군) 선택 ============
   REGION_TMY_MAP(백엔드)의 EPW 파일명 접두코드(KOR_CB, KOR_KB 등)가 실제 광역행정구역과
   1:1로 대응해서, 그 코드를 기준으로 도/광역시 그룹을 나눴다 - 임의로 지어낸 분류가 아니다. */
const PROVINCE_CITY_MAP = {
  '서울특별시': ['서울'],
  '인천광역시': ['인천'],
  '경기도': ['수원'],
  '대전광역시': ['대전'],
  '충청북도': ['청주'],
  '충청남도': ['보령', '천안', '서산'],
  '전북특별자치도': ['전주', '고창', '군산', '정읍', '남원'],
  '전라남도': ['진도', '목포', '순천'],
  '광주광역시': ['광주'],
  '대구광역시': ['대구'],
  '경상북도': ['안동', '구미', '포항', '상주', '울진'],
  '부산광역시': ['부산'],
  '울산광역시': ['울산'],
  '경상남도': ['거창', '진주', '통영'],
  '제주특별자치도': ['제주'],
};
const PROVINCE_EN = {
  '서울특별시': 'Seoul', '인천광역시': 'Incheon', '경기도': 'Gyeonggi-do', '대전광역시': 'Daejeon',
  '충청북도': 'Chungcheongbuk-do', '충청남도': 'Chungcheongnam-do', '전북특별자치도': 'Jeonbuk State',
  '전라남도': 'Jeollanam-do', '광주광역시': 'Gwangju', '대구광역시': 'Daegu', '경상북도': 'Gyeongsangbuk-do',
  '부산광역시': 'Busan', '울산광역시': 'Ulsan', '경상남도': 'Gyeongsangnam-do', '제주특별자치도': 'Jeju State',
};
const REGION_EN = {
  '전주':'Jeonju', '고창':'Gochang', '군산':'Gunsan', '정읍':'Jeongeup', '남원':'Namwon',
  '진도':'Jindo', '목포':'Mokpo', '순천':'Suncheon', '청주':'Cheongju', '보령':'Boryeong',
  '천안':'Cheonan', '서산':'Seosan', '인천':'Incheon', '안동':'Andong', '구미':'Gumi',
  '포항':'Pohang', '상주':'Sangju', '울진':'Uljin', '수원':'Suwon', '광주':'Gwangju',
  '거창':'Geochang', '진주':'Jinju', '통영':'Tongyeong', '부산':'Busan', '서울':'Seoul',
  '대구':'Daegu', '대전':'Daejeon', '울산':'Ulsan', '제주':'Jeju', '김제':'Gimje', '익산':'Iksan',
};
const FILM_NAME_EN = {
  'PE필름(0.08)':'PE Film (0.08mm)', 'PE필름(0.10)':'PE Film (0.10mm)', 'PE필름(0.15)':'PE Film (0.15mm)',
  'PO필름(0.08)':'PO Film (0.08mm)', 'PO필름(0.10)':'PO Film (0.10mm)', 'PO필름(0.15)':'PO Film (0.15mm)',
  'EVA필름(0.10)':'EVA Film (0.10mm)', 'EVA필름(0.08)':'EVA Film (0.08mm)', 'EVA필름(0.15)':'EVA Film (0.15mm)',
  'PVC':'PVC', '유리':'Glass', '불소필름':'Fluoropolymer Film',
  'PC(단층)':'Polycarbonate (single-layer)', 'PET필름(단층)':'PET Film (single-layer)',
};
const PROVINCE_JA = {
  '서울특별시': 'ソウル特別市', '인천광역시': '仁川広域市', '경기도': '京畿道', '대전광역시': '大田広域市',
  '충청북도': '忠清北道', '충청남도': '忠清南道', '전북특별자치도': '全北特別自治道',
  '전라남도': '全羅南道', '광주광역시': '光州広域市', '대구광역시': '大邱広域市', '경상북도': '慶尚北道',
  '부산광역시': '釜山広域市', '울산광역시': '蔚山広域市', '경상남도': '慶尚南道', '제주특별자치도': '済州特別自治道',
};
const REGION_JA = {
  '전주':'全州', '고창':'高敞', '군산':'群山', '정읍':'井邑', '남원':'南原',
  '진도':'珍島', '목포':'木浦', '순천':'順天', '청주':'清州', '보령':'保寧',
  '천안':'天安', '서산':'瑞山', '인천':'仁川', '안동':'安東', '구미':'亀尾',
  '포항':'浦項', '상주':'尚州', '울진':'蔚珍', '수원':'水原', '광주':'光州',
  '거창':'居昌', '진주':'晋州', '통영':'統営', '부산':'釜山', '서울':'ソウル',
  '대구':'大邱', '대전':'大田', '울산':'蔚山', '제주':'済州', '김제':'金堤', '익산':'益山',
};
const FILM_NAME_JA = {
  'PE필름(0.08)':'PEフィルム(0.08mm)', 'PE필름(0.10)':'PEフィルム(0.10mm)', 'PE필름(0.15)':'PEフィルム(0.15mm)',
  'PO필름(0.08)':'POフィルム(0.08mm)', 'PO필름(0.10)':'POフィルム(0.10mm)', 'PO필름(0.15)':'POフィルム(0.15mm)',
  'EVA필름(0.10)':'EVAフィルム(0.10mm)', 'EVA필름(0.08)':'EVAフィルム(0.08mm)', 'EVA필름(0.15)':'EVAフィルム(0.15mm)',
  'PVC':'PVC', '유리':'ガラス', '불소필름':'フッ素フィルム',
  'PC(단층)':'ポリカーボネート(単層)', 'PET필름(단층)':'PETフィルム(単層)',
};
function PROVINCE_LABELS(){ return currentLang === 'en' ? PROVINCE_EN : currentLang === 'ja' ? PROVINCE_JA : null; }
function CITY_LABELS(){ return currentLang === 'en' ? REGION_EN : currentLang === 'ja' ? REGION_JA : null; }
function FILM_LABELS(){ return currentLang === 'en' ? FILM_NAME_EN : currentLang === 'ja' ? FILM_NAME_JA : null; }

const FALLBACK_REGIONS = ['전주', '군산', '고창', '정읍', '남원'];   // API 실패 시 오프라인 예시(전북 5곳, 실제 백엔드 지원 지역만)
const FALLBACK_FILMS = ['PE필름(0.08)','PO필름(0.15)','EVA필름(0.10)','불소필름','유리','PC(단층)','PET필름(단층)'];
const NO_IR_FILMS = ['유리','불소필름','PC(단층)','PET필름(단층)'];
const FIXED_CROP = 'Tomato';
const DEFAULT_FILM = 'PO필름(0.15)';

let availableRegionSet = null;   // /api/v1/options에서 받은 실제 지원 지역 - null이면 오프라인(폴백) 모드

function fillSelect(select, items, preferredValue, labelMap){
  select.innerHTML = '';
  items.forEach(v=>{
    const o = document.createElement('option');
    o.value = v; o.textContent = (labelMap && labelMap[v]) || v;
    select.appendChild(o);
  });
  if(preferredValue && items.includes(preferredValue)){
    select.value = preferredValue;
  }
}

function citiesForProvince(province){
  const all = PROVINCE_CITY_MAP[province] || [];
  if(!availableRegionSet) return all;
  return all.filter(c => availableRegionSet.has(c));
}

function populateProvinceSelect(){
  const provinces = Object.keys(PROVINCE_CITY_MAP).filter(p => citiesForProvince(p).length > 0);
  fillSelect(el('f-province'), provinces, provinces.includes('전북특별자치도') ? '전북특별자치도' : provinces[0], PROVINCE_LABELS());
}

function populateCitySelect(preferredCity){
  const province = el('f-province').value;
  const cities = citiesForProvince(province);
  fillSelect(el('f-region'), cities, preferredCity, CITY_LABELS());
}

el('f-province').addEventListener('change', ()=> populateCitySelect());

async function loadOptions(){
  try{
    const res = await fetch(`${API_BASE}/api/v1/options`);
    if(!res.ok) throw new Error('options fetch failed');
    const data = await res.json();
    availableRegionSet = new Set(data.regions);
    el('region-status').textContent = '';
    populateProvinceSelect();
    populateCitySelect('군산');
    fillSelect(el('f-film'), data.film_types, DEFAULT_FILM, FILM_LABELS());
  }catch(e){
    availableRegionSet = new Set(FALLBACK_REGIONS);
    el('region-status').textContent = t('offlineNote');
    populateProvinceSelect();
    populateCitySelect('군산');
    fillSelect(el('f-film'), FALLBACK_FILMS, DEFAULT_FILM, FILM_LABELS());
  }
  syncIrTreated();    // 옵션 로드 후 실제 선택된 필름 기준으로 IR 토글 상태 재동기화
}
loadOptions();

function syncIrTreated(){
  const film = el('f-film').value;
  const irField = el('f-ir');
  if(NO_IR_FILMS.includes(film)){
    irField.checked = false;
    irField.disabled = true;
  } else {
    irField.disabled = false;
  }
}
el('f-film').addEventListener('change', syncIrTreated);

el('f-axis').addEventListener('input', e=>{
  el('axis-unit').textContent = `${e.target.value}° ${e.target.value==0?t('axisNorthSouth'):''}`;
  updateGreenhouse();
});
el('f-shading_rate').addEventListener('input', e=>{
  el('shading-unit').textContent = `${e.target.value}%`;
});
el('f-boiler_eff').addEventListener('input', e=>{
  el('boiler-eff-unit').textContent = `${e.target.value}%`;
});

function daysInMonth(month){
  const days = [31,29,31,30,31,30,31,31,30,31,30,31]; // TMY 기후데이터라 연도 없음 — 윤년 29일까지 허용
  return days[month-1] || 31;
}

function validate(){
  let ok = true;
  const aFloorField = el('f-a_floor').closest('.field');
  const aFloor = parseFloat(el('f-a_floor').value);
  if(!(aFloor > 0)){ aFloorField.classList.add('has-error'); ok = false; }
  else aFloorField.classList.remove('has-error');

  const ridgeField = el('f-h_ridge').closest('.field');
  const eave = parseFloat(el('f-h_eave').value);
  const ridge = parseFloat(el('f-h_ridge').value);
  if(!(ridge > eave)){ ridgeField.classList.add('has-error'); ok = false; }
  else ridgeField.classList.remove('has-error');

  const dayField = el('f-transplant_day').closest('.field');
  const dayError = el('day-error');
  const month = parseInt(el('f-transplant_month').value);
  const day = parseInt(el('f-transplant_day').value);
  if(!(day >= 1 && day <= daysInMonth(month))){
    dayField.classList.add('has-error'); dayError.classList.add('is-visible'); ok = false;
  } else {
    dayField.classList.remove('has-error'); dayError.classList.remove('is-visible');
  }

  el('btn-simulate').disabled = !ok;
  return ok;
}
['f-a_floor','f-span_width','f-n_span','f-h_eave','f-h_ridge'].forEach(id=>{
  el(id).addEventListener('input', ()=>{ validate(); updateGreenhouse(); });
});
['f-transplant_month','f-transplant_day'].forEach(id=>{
  el(id).addEventListener('input', validate);
});

/* ============ 3D 뷰어 (Three.js) ============ */
let scene, camera, renderer, ghGroup;
let rotY = 0.6, rotX = -0.25;
let dragging = false, lastX = 0, lastY = 0;
let axisRad = 0; // 온실 장축 방위각 (사용자 회전 각과 별개로 유지)
let zoom = 1, lastMaxDim = 10, lastLookY = 2; // 휠 확대/축소 상태 (updateGreenhouse가 새 지오메트리를 만들 때마다 유지되어야 함)
let lastViewerMetrics = null; // {spanWidth, nSpan, hEave, hRidge, length} - 언어 전환 시 readout 재렌더링용

const BED_HEIGHT_M = 0.6;   // [m] 재배 배드(트로프) 설치 높이 - 바닥에서 60cm
const BED_WIDTH_M = 0.4;    // [m] 배드 폭 (30~40cm 범위 상단 - 카메라가 멀어서 너무 얇으면 안 보임)

/* shared tomato-plant resources (reused across every instance for perf) */
let plantGeo;
let sharedMats;   // 배드/파이프/유인줄 등 재사용 재질 (initPlantResources에서 초기화)
function buildLeafShape(){
  // 줄기 쪽 0 → 끝 0.3, 뾰족한 잎사귀 실루엣
  const s = new THREE.Shape();
  s.moveTo(0, 0);
  s.quadraticCurveTo(0.09, 0.09, 0.3, 0);
  s.quadraticCurveTo(0.09, -0.09, 0, 0);
  return s;
}
function initPlantResources(){
  plantGeo = {
    stem: new THREE.CylinderGeometry(0.045, 0.055, 0.62, 8),
    branch: new THREE.CylinderGeometry(0.014, 0.02, 0.24, 5),
    leaf: new THREE.ShapeGeometry(buildLeafShape()),
    fruit: new THREE.SphereGeometry(0.07, 10, 10),
    string: new THREE.CylinderGeometry(0.006, 0.006, 1, 6),   // 유인줄 - 높이 1로 만들어두고 인스턴스별로 scale.y로 늘림
    fruitMats: [
      new THREE.MeshStandardMaterial({ color:0xC1442E, roughness:0.35, metalness:0.05 }),  // 빨강(잘 익음)
      new THREE.MeshStandardMaterial({ color:0xB23A26, roughness:0.35, metalness:0.05 }),  // 빨강(진함)
      new THREE.MeshStandardMaterial({ color:0xD9803A, roughness:0.4 }),                    // 주황(익어가는 중)
      new THREE.MeshStandardMaterial({ color:0x7A9A3E, roughness:0.5 })                     // 초록(아직 안 익음)
    ],
    // 빨강 비중을 높이고 초록은 드물게: 인덱스 0/1(빨강) 5칸, 2(주황) 1칸, 3(초록) 1칸
    fruitMatWeights: [0,0,0,1,1,2,3],
    stemMat: new THREE.MeshStandardMaterial({ color:0x4F7A38, roughness:0.85 }),
    leafMat: new THREE.MeshStandardMaterial({ color:0x4F8C3E, roughness:0.75, side:THREE.DoubleSide })
  };

  // 재배 배드(트로프)·파이프·유인줄 공용 재질 - 매 updateGreenhouse() 재빌드마다 새로 만들지 않고 재사용
  // 참고: 씬에 환경맵(envMap)이 없어서 metalness를 너무 높게 주면(0.7+) 반사할 게 없어 오히려
  // 칙칙하고 어둡게 보인다 - 그래서 파이프는 metalness를 낮추고 roughness/색상 대비로 "금속 느낌"을
  // 낸다. 트로프도 바닥(ground, 0xE3E0D2)과 명도차가 작으면 묻혀 보이므로 훨씬 밝은 백색을 쓴다.
  sharedMats = {
    trough: new THREE.MeshStandardMaterial({ color:0xFAFAF4, roughness:0.82, metalness:0.02 }),    // 백색 스티로폼 트로프 - 바닥과 뚜렷이 대비
    cocopeat: new THREE.MeshStandardMaterial({ color:0x5B4030, roughness:0.95 }),                  // 코코피트 배지(옅게)
    dripLine: new THREE.MeshStandardMaterial({ color:0x2A2A28, roughness:0.6 }),                   // 양액 공급 드립라인
    drainPipe: new THREE.MeshStandardMaterial({ color:0xC7C6C0, roughness:0.5, metalness:0.15 }),  // 배수관
    metalPipe: new THREE.MeshStandardMaterial({ color:0x9AA7B0, metalness:0.4, roughness:0.32 }),  // 아연도금 느낌 구조 파이프 - 하늘색 배경과 대비되는 진한 회청색
    string: new THREE.MeshStandardMaterial({ color:0xD9CDA3, roughness:0.9 }),                     // 유인줄(끈)
  };
}

function createTomatoPlant(seed){
  // k(세 번째 인자)로 반복문 인덱스를 섞어줘야 매 호출마다 다른 값이 나온다 (안 섞으면 같은 seed+a,b 조합은 항상 같은 값을 반환해 겹쳐버림)
  const rnd = (a,b,k=0)=> a + (Math.abs(Math.sin((seed+k)*99.13+a*7.7))%1)*(b-a);
  const group = new THREE.Group();

  const stem = new THREE.Mesh(plantGeo.stem, plantGeo.stemMat);
  stem.position.y = 0.31;
  stem.castShadow = true;
  group.add(stem);

  // 열매: 나선형(황금각)으로 고르게 감아 올려서 서로 겹치지 않게 배치
  const fruitCount = 8 + Math.floor(rnd(0,5,0.11));
  const GOLDEN = 2.39996;
  for(let i=0;i<fruitCount;i++){
    const wIdx = plantGeo.fruitMatWeights[Math.floor(rnd(0,7,i*3+1))%7];
    const mat = plantGeo.fruitMats[wIdx];
    const fruit = new THREE.Mesh(plantGeo.fruit, mat);
    const ang = i*GOLDEN + rnd(0,0.5,i*3+2);
    const r = 0.16 + rnd(0,0.05, i*3+3);
    const h = 0.06 + (i/(fruitCount-1))*0.5 + rnd(-0.02,0.02, i*3+4);
    fruit.position.set(Math.cos(ang)*r, h, Math.sin(ang)*r);
    group.add(fruit);
  }

  // 곁가지 2~3개 + 잎 4~6장을 중간중간 배치해 밋밋한 기둥에 변화를 줌
  const branchCount = 2 + Math.floor(rnd(0,2,600));
  for(let j=0;j<branchCount;j++){
    const bh = 0.14 + rnd(0,0.36, 610+j*7);
    const bang = rnd(0, Math.PI*2, 611+j*7);
    const branch = new THREE.Mesh(plantGeo.branch, plantGeo.stemMat);
    branch.position.set(Math.cos(bang)*0.10, bh, Math.sin(bang)*0.10);
    branch.rotation.z = Math.PI/2 - 0.35;
    branch.rotation.y = -bang;
    group.add(branch);
  }

  const leafCount = 4 + Math.floor(rnd(0,3,700));
  for(let j=0;j<leafCount;j++){
    const lh = 0.12 + rnd(0,0.42, 710+j*7);
    const lang = rnd(0, Math.PI*2, 711+j*7);
    const leaf = new THREE.Mesh(plantGeo.leaf, plantGeo.leafMat);
    leaf.position.set(Math.cos(lang)*0.06, lh, Math.sin(lang)*0.06);
    leaf.rotation.set(rnd(-0.15,0.35,712+j*7), -lang, 0);
    const ls = 0.8 + rnd(0,0.4, 713+j*7);
    leaf.scale.set(ls, ls, ls);
    group.add(leaf);
  }

  group.rotation.y = rnd(0, Math.PI*2, 0.21);
  const s = 1.7 + rnd(0,0.5, 0.31);
  group.scale.set(s,s,s);
  group.userData.topY = 0.78 * s;   // 유인줄이 매달리는 지점(생장점 근사) - 배드 상단 기준 상대 높이
  return group;
}

function buildCultivationBed(rowLength){
  // 배드 로컬좌표계: y=0이 배드 "윗면"(작물이 앉는 면) 기준 - 호출부에서 group.position.y = BED_HEIGHT_M로 배치
  const group = new THREE.Group();
  const troughH = 0.18;   // 카메라가 멀리서 온실 전체를 보는 구도라 너무 얇으면 안 보여서 다소 두껍게

  // 백색 스티로폼/C-트로프 몸체
  const trough = new THREE.Mesh(new THREE.BoxGeometry(BED_WIDTH_M, troughH, rowLength), sharedMats.trough);
  trough.position.y = -troughH / 2;
  trough.castShadow = true;
  trough.receiveShadow = true;
  group.add(trough);

  // 코코피트 배지 - 트로프 상단 안쪽에 옅게 얹힌 형태(U자형 홈 느낌만 근사)
  const mediumW = BED_WIDTH_M - 0.06;
  const medium = new THREE.Mesh(new THREE.BoxGeometry(mediumW, troughH * 0.45, rowLength - 0.08), sharedMats.cocopeat);
  medium.position.y = -troughH * 0.24;
  group.add(medium);

  // 양액 공급 드립라인(가느다란 검은 튜브) - 배드 한쪽 옆
  const dripLine = new THREE.Mesh(new THREE.CylinderGeometry(0.008, 0.008, rowLength, 6), sharedMats.dripLine);
  dripLine.rotation.x = Math.PI / 2;
  dripLine.position.set(BED_WIDTH_M * 0.5 + 0.02, 0.015, 0);
  group.add(dripLine);

  // 배수관(연한 회색, 더 굵음) - 배드 반대쪽 아래
  const drainPipe = new THREE.Mesh(new THREE.CylinderGeometry(0.02, 0.02, rowLength, 8), sharedMats.drainPipe);
  drainPipe.rotation.x = Math.PI / 2;
  drainPipe.position.set(-BED_WIDTH_M * 0.5 - 0.03, -troughH * 0.7, 0);
  group.add(drainPipe);

  return group;
}

function addTomatoRows(spanWidth, nSpan, length, totalWidth, hEave, hRidge){
  const rowOffsets = [0.28, 0.72]; // 스팬 폭 내 재배열 위치 비율 (벽쪽 ~ 안쪽)
  const maxPerRow = 10;
  const count = Math.max(2, Math.min(maxPerRow, Math.floor(length / 2.2)));
  const margin = length * 0.06;
  const spacing = (length - margin*2) / (count - 1 || 1);

  // 유인줄이 매달리는 가로 지지 파이프 높이 - 처마보다 살짝 위, 동고보다 살짝 아래로 클램프
  const trellisHeight = Math.min(hRidge - 0.3, Math.max(hEave + 0.3, 2.3));

  let seed = 1;
  for(let i=0;i<nSpan;i++){
    const spanX0 = i*spanWidth - totalWidth/2;
    rowOffsets.forEach(offset=>{
      const x = spanX0 + spanWidth*offset;

      // 재배 배드(트로프) - 열 전체 길이를 감싸는 하나의 긴 오브젝트
      const bed = buildCultivationBed(length);
      bed.position.set(x, BED_HEIGHT_M, 0);
      ghGroup.add(bed);

      // 가로 지지 파이프(유인줄이 걸리는 상부 와이어) - 아연도금 금속 재질
      const trellisPipe = new THREE.Mesh(new THREE.CylinderGeometry(0.02, 0.02, length, 6), sharedMats.metalPipe);
      trellisPipe.rotation.x = Math.PI / 2;
      trellisPipe.position.set(x, trellisHeight, 0);
      ghGroup.add(trellisPipe);

      for(let j=0;j<count;j++){
        const z = -length/2 + margin + j*spacing;
        const plant = createTomatoPlant(seed++);
        plant.position.set(x, BED_HEIGHT_M, z);
        ghGroup.add(plant);

        // 유인줄: 상부 지지 파이프 → 식물 생장점(topY)까지, 공유 지오메트리를 세로로 스케일해서 재사용
        const topWorldY = BED_HEIGHT_M + (plant.userData.topY || 1.0);
        const stringLen = Math.max(trellisHeight - topWorldY, 0.05);
        const string = new THREE.Mesh(plantGeo.string, sharedMats.string);
        string.scale.y = stringLen;
        string.position.set(x, topWorldY + stringLen / 2, z);
        ghGroup.add(string);
      }
    });
  }
}

function initViewer(){
  const wrap = el('viewer');
  const w = wrap.clientWidth, h = wrap.clientHeight;

  scene = new THREE.Scene();
  // 대시보드 라이트 모드 톤앤매너(--paper:#F4F6FB 계열)와 자연스럽게 어우러지도록 하늘 그라데이션
  // 대신 은은한 쿨그레이/라이트 블루 단색 배경을 쓴다.
  scene.background = new THREE.Color(0xEEF2F6);
  camera = new THREE.PerspectiveCamera(38, w/h, 0.1, 500);

  renderer = new THREE.WebGLRenderer({ antialias:true, alpha:true });
  renderer.setSize(w, h);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio,2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  wrap.appendChild(renderer.domElement);

  const hemi = new THREE.HemisphereLight(0xffffff, 0xd8d4c4, 1.0);
  scene.add(hemi);
  const dir = new THREE.DirectionalLight(0xffffff, 0.65);
  dir.position.set(4,6,3);
  dir.castShadow = true;
  dir.shadow.mapSize.set(1024, 1024);
  dir.shadow.camera.near = 0.5;
  dir.shadow.camera.far = 80;
  dir.shadow.camera.left = -40;
  dir.shadow.camera.right = 40;
  dir.shadow.camera.top = 40;
  dir.shadow.camera.bottom = -40;
  dir.shadow.bias = -0.0015;
  scene.add(dir);

  ghGroup = new THREE.Group();
  scene.add(ghGroup);
  initPlantResources();

  wrap.addEventListener('pointerdown', e=>{
    dragging = true; lastX = e.clientX; lastY = e.clientY;
  });
  window.addEventListener('pointerup', ()=> dragging = false);
  window.addEventListener('pointermove', e=>{
    if(!dragging) return;
    rotY += (e.clientX - lastX) * 0.008;
    rotX += (e.clientY - lastY) * 0.006;
    rotX = Math.max(-0.9, Math.min(0.15, rotX));
    lastX = e.clientX; lastY = e.clientY;
  });
  wrap.addEventListener('wheel', e=>{
    e.preventDefault();
    zoom *= Math.exp(e.deltaY * 0.0015);
    zoom = Math.max(0.35, Math.min(2.5, zoom));
    applyCameraFraming();
  }, { passive:false });

  animate();
  updateGreenhouse();
}

function animate(){
  requestAnimationFrame(animate);
  if(ghGroup){
    ghGroup.rotation.y = rotY + axisRad;
    ghGroup.rotation.x = rotX;
  }
  renderer.render(scene, camera);
}

function buildSpanShape(width, hEave, hRidge){
  // 아치형(터널) 지붕 단면 — 계산 엔진이 가정하는 형상과 일치시킴 (삼각지붕 아님)
  // rise/r_arch/arc_angle 공식은 백엔드 FRONTEND_HANDOFF 문서 기준
  const s = new THREE.Shape();
  s.moveTo(0,0);
  s.lineTo(0,hEave);

  const rise = Math.max(hRidge - hEave, 0.01);
  const rArch = (width*width)/(8*rise) + rise/2;
  const halfAngle = Math.asin(Math.min(1, (width/2)/rArch));
  const cx = width/2, cy = hRidge - rArch;
  const segments = 24;
  for(let i=0;i<=segments;i++){
    const t = i/segments;
    const theta = (Math.PI/2 + halfAngle) - t*(2*halfAngle); // 왼쪽 스프링포인트 → 정점 → 오른쪽 스프링포인트
    s.lineTo(cx + rArch*Math.cos(theta), cy + rArch*Math.sin(theta));
  }

  s.lineTo(width, 0);
  s.lineTo(0, 0);
  return s;
}

function updateViewerReadoutLabels(){
  if(!lastViewerMetrics) return;
  const {spanWidth, nSpan, hEave, hRidge, length} = lastViewerMetrics;
  el('viewer-readout').innerHTML =
    `${t('viewerSpan')}&nbsp;&nbsp;<b>${spanWidth.toFixed(1)}m × ${nSpan}</b><br>` +
    `${t('viewerEaveRidge')}&nbsp;&nbsp;<b>${hEave.toFixed(1)} / ${hRidge.toFixed(1)}m</b><br>` +
    `${t('viewerLength')}&nbsp;&nbsp;<b>${length.toFixed(1)}m</b>`;
}

function updateGreenhouse(){
  if(!ghGroup) return;
  while(ghGroup.children.length) ghGroup.remove(ghGroup.children[0]);

  const spanWidth = Math.max(parseFloat(el('f-span_width').value)||7, 0.5);
  const nSpan = Math.max(parseInt(el('f-n_span').value)||1, 1);
  const hEave = Math.max(parseFloat(el('f-h_eave').value)||3, 0.1);
  const hRidge = Math.max(parseFloat(el('f-h_ridge').value)||5, hEave+0.1);
  const aFloor = Math.max(parseFloat(el('f-a_floor').value)||900, 1);
  const axisDeg = parseFloat(el('f-axis').value)||0;

  const totalWidth = spanWidth * nSpan;
  const length = Math.max(aFloor / totalWidth, 1);

  const shape = buildSpanShape(spanWidth, hEave, hRidge);
  const extrudeSettings = { depth: length, bevelEnabled:false, steps:1 };
  const geo = new THREE.ExtrudeGeometry(shape, extrudeSettings);
  geo.translate(0, 0, -length/2); // 중심을 z=0 기준으로 정렬 (길이 방향)

  // 피복재(비닐) - 아주 옅은 반투명 백색/블루 셰이딩으로, 뒤쪽 그리드가 자연스럽게 비쳐 보이게 함
  const structMat = new THREE.MeshStandardMaterial({
    color: 0xEFF4FB, transparent:true, opacity:0.1,
    side: THREE.DoubleSide, roughness:0.6, metalness:0.05,
    depthWrite:false   // opacity가 낮아 겹치는 면끼리 서로 가려버리는 정렬 아티팩트를 방지
  });
  // linewidth는 대부분의 브라우저(ANGLE/WebGL)에서 1px로 고정 렌더링되는 알려진 제약이 있어
  // 값을 키워도 실제 두께 변화는 플랫폼에 따라 보이지 않을 수 있다 - 그래도 명시는 해둔다.
  const edgeMat = new THREE.LineBasicMaterial({ color:0x2563EB, linewidth:2 });

  for(let i=0;i<nSpan;i++){
    const mesh = new THREE.Mesh(geo, structMat);
    mesh.position.x = i*spanWidth - totalWidth/2;
    ghGroup.add(mesh);

    const edges = new THREE.EdgesGeometry(geo, 20);
    const line = new THREE.LineSegments(edges, edgeMat);
    line.position.x = i*spanWidth - totalWidth/2;
    ghGroup.add(line);

    // 동고(ridge) 금속 파이프 - 스팬별 아치 정점을 따라 설치되는 구조 파이프, 아연도금 느낌 재질
    const ridgeX = i*spanWidth - totalWidth/2 + spanWidth/2;
    const ridgePipe = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.035, length, 8), sharedMats.metalPipe);
    ridgePipe.rotation.x = Math.PI/2;
    ridgePipe.position.set(ridgeX, hRidge, 0);
    ghGroup.add(ridgePipe);
  }

  // 처마(eave)/거터 금속 파이프 - 스팬 사이 경계마다 하나씩(양 끝 포함 n_span+1개), 인접 스팬끼리 공유
  for(let i=0;i<=nSpan;i++){
    const eaveX = i*spanWidth - totalWidth/2;
    const eavePipe = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.03, length, 8), sharedMats.metalPipe);
    eavePipe.rotation.x = Math.PI/2;
    eavePipe.position.set(eaveX, hEave, 0);
    ghGroup.add(eavePipe);
  }

  // ground plane
  const groundW = totalWidth*1.6, groundD = length*1.3;
  const groundGeo = new THREE.PlaneGeometry(groundW, groundD);
  const groundMat = new THREE.MeshStandardMaterial({ color:0xE9EDF2, roughness:1 });   // 쿨그레이 톤 - 대시보드 UI와 통일
  const ground = new THREE.Mesh(groundGeo, groundMat);
  ground.rotation.x = -Math.PI/2;
  ground.position.y = -0.01;
  ground.receiveShadow = true;
  ghGroup.add(ground);

  // 바닥 그리드: 온실 규격을 한눈에 가늠할 수 있는 기준선
  const gridDivisions = Math.max(4, Math.round(Math.max(groundW, groundD) / 2));
  const grid = new THREE.GridHelper(Math.max(groundW, groundD), gridDivisions, 0xCBD5E1, 0xCBD5E1);   // 옅은 스틸 블루/회색 - UI 테두리(--rule)와 통일
  grid.position.y = 0.001;
  ghGroup.add(grid);

  addTomatoRows(spanWidth, nSpan, length, totalWidth, hEave, hRidge);

  axisRad = axisDeg * Math.PI/180;

  // camera framing (zoom은 유지한 채로 새 지오메트리 크기에 맞춰 기준 거리만 갱신)
  lastMaxDim = Math.max(totalWidth, length, hRidge*2);
  lastLookY = hRidge*0.4;
  applyCameraFraming();

  lastViewerMetrics = {spanWidth, nSpan, hEave, hRidge, length};
  updateViewerReadoutLabels();
}

function applyCameraFraming(){
  const d = lastMaxDim * zoom;
  camera.position.set(d*0.9, d*0.55, d*0.9);
  camera.lookAt(0, lastLookY, 0);
}

initViewer();
window.addEventListener('resize', ()=>{
  const wrap = el('viewer');
  const w = wrap.clientWidth, h = wrap.clientHeight;
  camera.aspect = w/h; camera.updateProjectionMatrix();
  renderer.setSize(w,h);
});

/* ============ 시뮬레이션 실행 ============ */
function buildRequestBody(){
  return {
    region: el('f-region').value,
    crop_type: FIXED_CROP,
    a_floor: parseFloat(el('f-a_floor').value),
    span_width: parseFloat(el('f-span_width').value),
    n_span: parseInt(el('f-n_span').value),
    h_eave: parseFloat(el('f-h_eave').value),
    h_ridge: parseFloat(el('f-h_ridge').value),
    film_type: el('f-film').value,
    ir_treated: el('f-ir').checked,
    heating_capacity_w_per_m2: parseFloat(el('f-heating_cap').value),
    has_shading_screen: el('f-shading').checked,
    shading_rate: parseFloat(el('f-shading_rate').value)/100,
    greenhouse_axis_deg: parseFloat(el('f-axis').value),
    transplant_month: parseInt(el('f-transplant_month').value),
    transplant_day: parseInt(el('f-transplant_day').value),
    kerosene_price_won_per_l: parseFloat(el('f-kerosene_price').value),
    boiler_efficiency: parseFloat(el('f-boiler_eff').value)/100,
    electric_system_type: el('f-electric_system').value,
    electric_cop: null,
    include_hourly: false
  };
}

function setStatus(state){
  const status = el('summary-status');
  status.dataset.state = state;
  const key = 'status' + state.charAt(0).toUpperCase() + state.slice(1);
  status.textContent = t(key);
}

const NUMBER_LOCALES = { ko:'ko-KR', en:'en-US', ja:'ja-JP' };
function fmt(n, digits=0){
  if(n===undefined||n===null||isNaN(n)) return '—';
  return Number(n).toLocaleString(NUMBER_LOCALES[currentLang] || 'ko-KR', {maximumFractionDigits:digits, minimumFractionDigits:digits});
}

/* ============ 차트 커스텀 툴팁 ============
   SVG 네이티브 <title>은 브라우저 기본 툴팁이라 전혀 스타일링이 안 된다 - 대신 HTML 오버레이
   div 하나를 만들어두고, 각 월별 컬럼 위에 투명 히트박스를 깔아 마우스 이벤트로 직접 그린다. */
function ensureChartTooltip(){
  let tip = document.getElementById('chart-tooltip');
  if(!tip){
    tip = document.createElement('div');
    tip.id = 'chart-tooltip';
    tip.className = 'chart-tooltip';
    document.body.appendChild(tip);
  }
  return tip;
}

function positionChartTooltip(tip, evt){
  const pad = 16;
  let left = evt.clientX;
  let top = evt.clientY - pad;
  // 화면 오른쪽/위쪽 경계를 넘어가면 툴팁이 잘리지 않도록 살짝 보정
  const vw = window.innerWidth, vh = window.innerHeight;
  const rect = tip.getBoundingClientRect();
  if(left + rect.width/2 > vw - 8) left = vw - rect.width/2 - 8;
  if(left - rect.width/2 < 8) left = rect.width/2 + 8;
  if(top - rect.height < 8) top = evt.clientY + pad + rect.height;
  tip.style.left = `${left}px`;
  tip.style.top = `${top}px`;
}

function renderChart(monthly){
  const area = el('chart-area');
  if(!monthly || !monthly.length){
    area.innerHTML = `<div class="empty-state">${t('chartEmpty')}</div>`;
    return;
  }
  const monthNames = t('monthNames');
  const maxVal = Math.max(...monthly.map(m=>Math.max(m.heating_kwh, m.cooling_kwh))) || 1;
  const chartH = 180;
  const chartW = 780;
  const colW = chartW/monthly.length;

  let svg = `<svg width="100%" height="${chartH+30}" viewBox="0 0 ${chartW} ${chartH+30}" preserveAspectRatio="none">`;
  // 호버 시 해당 월 컬럼을 감싸는 강조 영역 - 둔탁한 실선 대신 옅은 점선 + 소프트 채움
  svg += `<rect class="chart-hover-rect" x="0" y="0" width="${colW}" height="${chartH}" fill="#2A6FDB" fill-opacity="0.05" stroke="#94A3B8" stroke-width="1" stroke-dasharray="3,3" style="opacity:0;pointer-events:none;"/>`;

  monthly.forEach((m,i)=>{
    const x0 = i*colW;
    const hH = (m.heating_kwh/maxVal)*chartH;
    const cH = (m.cooling_kwh/maxVal)*chartH;
    const barW = colW*0.32;
    const monthLabel = monthNames[m.month-1];
    svg += `<rect x="${x0+colW*0.14}" y="${chartH-hH}" width="${barW}" height="${hH}" fill="#E0503F" rx="3"/>`;
    svg += `<rect x="${x0+colW*0.52}" y="${chartH-cH}" width="${barW}" height="${cH}" fill="#3B8FE0" rx="3"/>`;
    svg += `<text x="${x0+colW/2}" y="${chartH+18}" text-anchor="middle" font-family="Inter, -apple-system, BlinkMacSystemFont, sans-serif" font-size="11.5" font-weight="500" fill="#94A3B8">${monthLabel}</text>`;

    // 연도가 넘어가는 지점(정식월 기준 재배연차가 바뀌는 경계)에 점선 구분선 표시
    const prev = monthly[i-1];
    if(prev && (prev.cultivation_year_offset ?? 0) !== (m.cultivation_year_offset ?? 0)){
      svg += `<line x1="${x0}" y1="0" x2="${x0}" y2="${chartH}" stroke="#D8DEE8" stroke-width="1" stroke-dasharray="3,3"/>`;
    }

    // 히트박스: 막대 자체보다 넓게(컬럼 전체 높이) 깔아서 어디를 호버해도 반응하게 함
    svg += `<rect class="chart-hit" data-idx="${i}" x="${x0}" y="0" width="${colW}" height="${chartH}" fill="transparent" pointer-events="all"/>`;
  });
  svg += `</svg>`;
  area.innerHTML = svg;

  const hoverRect = area.querySelector('.chart-hover-rect');
  const tip = ensureChartTooltip();
  area.querySelectorAll('.chart-hit').forEach(hit=>{
    const m = monthly[parseInt(hit.dataset.idx, 10)];
    const monthLabel = monthNames[m.month-1];
    hit.addEventListener('mouseenter', evt=>{
      hoverRect.setAttribute('x', hit.getAttribute('x'));
      hoverRect.setAttribute('width', hit.getAttribute('width'));
      hoverRect.style.opacity = '1';
      tip.innerHTML =
        `<div class="chart-tooltip-header">${monthLabel}</div>` +
        `<div class="chart-tooltip-row"><span class="dot" style="background:#E0503F"></span><span class="lbl">${t('chartHeatingLegend')}</span><span class="val">${fmt(m.heating_kwh)}</span><span class="unit">kWh</span></div>` +
        `<div class="chart-tooltip-row"><span class="dot" style="background:#3B8FE0"></span><span class="lbl">${t('chartCoolingLegend')}</span><span class="val">${fmt(m.cooling_kwh)}</span><span class="unit">kWh</span></div>`;
      tip.classList.add('is-visible');
      positionChartTooltip(tip, evt);
    });
    hit.addEventListener('mousemove', evt=> positionChartTooltip(tip, evt));
    hit.addEventListener('mouseleave', ()=>{
      tip.classList.remove('is-visible');
      hoverRect.style.opacity = '0';
    });
  });
}

function renderCost(cost){
  if(!cost){
    el('cost-kerosene').innerHTML = `— <span class="unit">${t('won10k')}</span>`;
    el('cost-kerosene-sub').textContent = fillTpl(t('keroseneUsedTpl'), {n:'—'});
    el('cost-electric').innerHTML = `— <span class="unit">${t('won10k')}</span>`;
    el('cost-electric-sub').textContent = fillTpl(t('electricSubTpl'), {a:'—', b:'—'});
    return;
  }
  const man = won => fmt(won/10000, 0);
  el('cost-kerosene').innerHTML = `${man(cost.kerosene_cost_won)} <span class="unit">${t('won10k')}</span>`;
  el('cost-kerosene-sub').textContent = fillTpl(t('keroseneUsedTpl'), {n:fmt(cost.kerosene_liters,0)});
  el('cost-electric').innerHTML = `${man(cost.electricity_cost_won)} <span class="unit">${t('won10k')}</span>`;
  el('cost-electric-sub').textContent = fillTpl(t('electricSubTpl'), {a:man(cost.electricity_usage_cost_won), b:man(cost.electricity_base_charge_won)});
}

function applyResult(data, skipStore){
  el('stat-heating').innerHTML = `${fmt(data.annual_heating_kwh)} <span class="unit">kWh</span>`;
  el('stat-heating-sub').textContent = `${t('perM2')} ${fmt(data.annual_heating_kwh_per_m2,1)} kWh/m²`;
  el('stat-cooling').innerHTML = `${fmt(data.annual_cooling_kwh)} <span class="unit">kWh</span>`;
  el('stat-cooling-sub').textContent = `${t('perM2')} ${fmt(data.annual_cooling_kwh_per_m2,1)} kWh/m²`;
  el('stat-peak-heating').innerHTML = `${fmt(data.peak_heating_kw,1)} <span class="unit">kW</span>`;
  el('stat-peak-cooling').innerHTML = `${fmt(data.peak_cooling_kw,1)} <span class="unit">kW</span>`;

  renderChart(data.monthly);
  renderCost(data.heating_cost);

  const regionLabel = (CITY_LABELS() && CITY_LABELS()[buildRequestBody().region]) || buildRequestBody().region;
  el('summary-desc').textContent = fillTpl(t('summaryDoneTpl'), {crop: data.crop_type, region: regionLabel});
  setStatus('done');

  if(!skipStore){
    lastResult = data;
  }
}

let isSimulating = false;    // 연속 클릭/중복 요청 방지 (Debounce) - 이전 요청이 끝나기 전엔 새 요청을 막는다.

async function runSimulation(){
  if(isSimulating) return;
  if(!validate()) return;
  isSimulating = true;

  const btn = el('btn-simulate');
  const label = el('btn-simulate-label');
  const errBox = el('form-error');
  errBox.style.display = 'none';
  btn.disabled = true;
  btn.classList.add('is-loading');
  label.textContent = t('runBtnLoading');
  setStatus('computing');
  el('summary-desc').textContent = t('summaryComputing');

  try{
    const controller = new AbortController();
    const clientTimeout = setTimeout(()=>controller.abort(), 100000); // 서버 504(90초)보다 여유를 둔 클라이언트측 안전장치
    let res;
    try{
      res = await fetch(`${API_BASE}/api/v1/simulate`, {
        method:'POST',
        headers:{ 'Content-Type':'application/json' },
        body: JSON.stringify(buildRequestBody()),
        signal: controller.signal
      });
    } finally {
      clearTimeout(clientTimeout);
    }
    if(!res.ok){
      const errData = await res.json().catch(()=>({detail:`HTTP ${res.status}`}));
      throw new Error(errData.detail || `HTTP ${res.status}`);
    }
    const data = await res.json();
    applyResult(data);

  }catch(e){
    const message = e.name === 'AbortError'
      ? t('timeoutMsg')
      : `${t('reqFailedPrefix')}${e.message}${t('serverCheckSuffix')}`;
    errBox.style.display = 'block';
    errBox.textContent = message;
    setStatus('error');
    el('summary-desc').textContent = t('summaryErr');
  }finally{
    isSimulating = false;
    btn.disabled = false;
    btn.classList.remove('is-loading');
    label.textContent = t('runBtn');
  }
}

/* ============ 샘플 데이터 미리보기 (백엔드 서버 없이 UI 확인용) ============ */
el('btn-simulate').addEventListener('click', runSimulation);
syncIrTreated();
validate();
applyStaticI18n();
