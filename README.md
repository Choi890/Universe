# Universe - 3D Solar System

Ursina/Panda3D로 만든 3D 우주 관측 프로젝트입니다. JPL 궤도력과 NASA·ESA·JAXA 탐사 관측 자료를 사용하며, 실제 크기와 거리를 동일한 배율로 적용한 태양계 지도에서 시작해 우리은하, 성운, 외부 은하, 외계 행성계까지 이어서 볼 수 있습니다. 폴더와 모듈 구성은 [PROJECT_STRUCTURE.md](PROJECT_STRUCTURE.md)에 정리했습니다.

## 구현 범위

- Hipparcos 관측 카탈로그 기반 별 25,709개의 위치와 겉보기 밝기
- 태양, 8개 행성, Ceres, Pluto
- 자연위성 39개(달, 화성·목성·토성·천왕성·해왕성·명왕성의 위성)
- JPL NAIF 기준 적도·극 반지름을 반영한 타원체와 화성·달의 레이저 고도 지형
- NASA 임무 영상과 허블 관측 지도를 사용한 천체 표면
- SDO/HMI 가시광 관측 기반 태양 광구, 위도별 차등 자전, 시간에 따라 변하는 입상 질감
- NASA 기반 지구 낮 표면, 야간 도시광, 구름 맵
- 지구 전용 낮/밤 경계, 대기 림, 석양 림, 바다 반사 셰이더
- 태양 방향 기반 행성 조명, 야간면, 대기 림 셰이더
- 금성의 구름 보기와 Magellan 레이더 지표 보기
- 카시니 ISS 토성 RGB 지도와 허블 OPAL 목성·천왕성·해왕성 구름 지도
- 금성·지구·화성·목성·토성·천왕성·해왕성의 시간에 따라 움직이는 대기
- 소행성·카이퍼 벨트 천체 32개와 혜성 4개(67P, 빌트 2, 하틀리 2, 템펠 1)의 관측 형상 모델. 디디모스·디모르포스, 이토카와, 류구, 루테티아, 아로코트 등 탐사선 방문 천체 포함
- 토성 고리의 D·C·B·A·F 구간과 카시니 간극, 목성·천왕성·해왕성의 관측 반지름 기반 고리
- JPL DE440s·NAIF 위성 커널·Horizons 기반 태양, 행성, 위성 및 소행성의 위치
- IAU 기준 회전축과 자전 위상, JPL 위치를 샘플링한 지도 궤적
- 거리의 제곱에 반비례하는 일조량, 행성과 위성 사이의 본그림자와 반그림자
- 궤도 관측 카메라와 6자유도 자유 비행 카메라
- 기본값이 현실과 같은 1초=1초 시간 흐름
- 필요할 때 조절 가능한 시간 배속 시뮬레이션(1/1024배~4096배)
- Gaia·Hipparcos 카탈로그 기반 우리은하 3D 지도와 별의 시간에 따른 운동
- 허블·웹·찬드라 공개 자료로 만든 성운과 초신성 잔해의 3D 가스 렌더링
- 국부 우주의 은하·은하단 지도와 NASA Exoplanet Archive 기반 외계 행성계
- 궁수자리 A* 주위 S성단 39개 별의 관측 궤도와 EHT 블랙홀 영상을 실제 크기로 배치한 은하 중심 장면
- New Horizons 고도 자료로 만든 명왕성·카론 지형
- 창 해상도에 맞춰 두께를 유지하는 계단 없는(안티에일리어싱) 궤도선

## 설치

이 PC에 설정된 환경에서는 프로젝트 폴더의 `Universe.exe`를 더블클릭하면 실행됩니다. 실행 파일은 같은 폴더의 `run.py`와 자산을 사용합니다.

다른 Windows PC에 프로젝트를 복사할 때는 Python 3.12 이상을 설치하고 프로젝트 폴더에서 한 번 실행합니다.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 실행

Windows에서는 `Universe.exe`를 엽니다. 실행 파일을 다시 빌드할 때는 `powershell -ExecutionPolicy Bypass -File scripts/build_launcher.ps1`을 사용합니다. 콘솔로 실행할 때는 다음 명령을 사용합니다.

```powershell
.\.venv\Scripts\python.exe run.py
```

## 조작

모든 관찰 화면에서 좌·우 버튼 드래그 또는 방향키로 회전하고, Z/X로 기울이며, 휠로 부드럽게 확대·축소합니다. 개별 천체 관찰 중에는 PgUp/PgDn으로 이전·다음 천체를 보고 Esc로 돌아갑니다. 태양계와 외계행성계에서 Space는 재생·정지를 전환합니다.

성운 관찰 화면에서 `I`로 다음 공개 관측 사진을, `Shift+I`로 이전 사진을 봅니다. 목록의 끝을 지나면 사진을 닫습니다.
백조자리 고리에서는 `U`로 잔해 중심과 동쪽·서쪽 베일 성운, 북동쪽 가장자리 사이를 이동합니다.

| 화면 | 조작 |
| --- | --- |
| 태양계 지도 | 천체나 이름을 클릭해 관찰합니다. 좌·우 버튼 드래그 또는 방향키로 회전하고, `WASD`나 휠 버튼 드래그로 지도 중심을 옮깁니다. 휠로 부드럽게 확대·축소합니다. |
| 천체 관찰 | 좌·우 버튼 드래그 또는 방향키로 천체를 둘러봅니다. 휠로 확대·축소하고, `Z/X`로 화면을 기울입니다. `R`은 카메라를 기본 위치로 되돌리고, 금성의 `V`는 레이더 지표를 전환합니다. |
| 자유 비행 | `C`로 진입합니다. 마우스 또는 방향키로 시점을 돌리고, `WASD`로 전후좌우, `Space/Ctrl` 또는 `E/Q`로 상승·하강합니다. `Shift`는 가속, `Alt`는 정밀 이동, 휠은 순항 속도 조절, `Z/X`는 롤, `R`은 롤 초기화입니다. 천체 가까이에서는 자동으로 감속합니다. |
| 탐사선 궤도 | 실제 비율의 관찰 화면에서 `J`를 누르면 현재 위치에서 관찰 대상 주위의 초기 원궤도 속도로 출발합니다. 이후 태양, 행성, 위성 및 소행성의 중력을 받아 움직입니다. `J`를 한 번 더 누르면 자유 비행으로 돌아갑니다. |
| 천체 선택 | `Tab` 목록에서 `Q/E`로 분류를 바꾸고, 클릭하거나 방향키와 `Enter`로 선택합니다. `2–9`는 수성부터 해왕성까지 바로 이동합니다. `F`는 커서나 조준점 아래 천체를 관찰합니다. |
| 돌아가기 | 관찰 중 `Esc`는 이전 지도 또는 비행 위치로 돌아갑니다. 비행 중 `Esc`는 커서를 해제하며, 다시 누르면 지도로 돌아갑니다. 우클릭으로 마우스 시점을 다시 고정합니다. `1`은 태양계 전체 보기입니다. |
| 우리은하 | `B`로 우리은하를 열고 `End`로 원반을 정면에서 봅니다. 드래그 또는 방향키로 회전하고 `WASD`나 휠 버튼 드래그로 지도 중심을 옮깁니다. `2`는 태양 근방, `3`은 은하 전체, `4`는 궁수자리 A*, `5`는 항성계 표식, `Tab`은 이름·Gaia ID 검색, `1`은 태양계입니다. |
| 성운 | 은하 지도에서 `6`을 누르거나 `Tab`에서 `M42`, `M16`, `M57` 등을 검색합니다. 3D 모델이 있는 성운의 분홍색 점을 클릭하면 지도에서 가스 구름까지 이동합니다. 관찰 중에는 드래그 또는 방향키로 둘러볼 수 있습니다. `Page Up/Down`은 성운 선택, `O`는 공개 출처, `Esc`는 지도 복귀입니다. 게성운과 카시오페이아 A는 `G`로 NASA 공개 모델을 볼 수 있습니다. |
| 외부 은하·은하단 | 은하 지도에서 `7`을 누릅니다. `Page Up/Down` 또는 `Tab` 검색으로 M31, M33, Virgo, Fornax 등을 엽니다. 여기서 `End`는 거대 구조, `Home`은 국부 우주입니다. |
| 은하 중심 S성단 | 은하 지도에서 `4`로 궁수자리 A*를 선택한 뒤 `Enter`를 누르면 S성단으로 들어갑니다. 거리 단위는 AU로 바뀝니다. `Space`는 1초에 1년 속도로 궤도를 재생하고, `Page Up/Down`으로 블랙홀과 각 별을 차례로 선택하며, `O`는 출처를 엽니다. |
| 항성·외계행성계 | 은하 지도에서 `8`로 TRAPPIST-1을 엽니다. `Tab`으로 항성계나 행성 이름을 검색합니다. 지도에 좌표와 거리가 있는 항성계는 지도상의 위치를 거쳐 접근합니다. `Page Up/Down`으로 대상을 선택하고 `Space`로 궤도를 재생합니다. |
| 자연위성 | 태양계에서 `U`를 누르면 달부터 히드라까지 39개 위성의 근접 관찰 화면을 순서대로 엽니다. 포보스, 데이모스, 토성의 작은 위성 등은 관측된 불규칙한 3D 형상을 사용합니다. |
| 관측 시점 (`V`) | 관찰 중인 천체에 따라 다르게 동작합니다. 금성은 레이더 지표, 타이탄은 근적외선 지표를 전환합니다. 67P, 아로코트, 레아, 히페리온, 빌트 2·하틀리 2·템펠 1 혜성은 탐사선 근접 관측 시점으로 이동합니다. 디디모스·디모르포스는 Hera의 충돌구 사진을 표시합니다. |
| 지형 구역 (`Y`) | 67P 관찰 중 SHAP7 지형 구역 색 표시를 켜고 끕니다. |

표시와 시간 단축키

- `K`로 실제 비율 보기와 확대 보기를 전환합니다. 실제 비율의 전체 지도에서는 `Tab` 또는 `2–9`로 작은 천체를 찾을 수 있습니다.
- `O`: 궤도선 표시 토글
- `L`: 라벨 표시 토글
- `M`: 위성 표시 토글
- `P` 또는 `Space`: 일시정지
- `H`: 태양계 지도에서 주요 성운 방향을 차례로 가리킴
- `G`로 시간 배속을 1024배로 전환하면 대기 이동을 빠르게 볼 수 있습니다. 한 번 더 누르면 이전 배속으로 돌아갑니다.
- `T`: 현재 실제 UTC 시각으로 다시 동기화하고 1배속으로 복귀
- `[` / `]`: 시간 배속 감소/증가

## 우리은하 관측 지도

좌표는 태양계를 원점으로 둔 은하 좌표계이고 렌더링 단위는 파섹입니다. 가까운 별을 클릭하면 Gaia 식별자, 겉보기 G등급과 카탈로그 거리 구간을 볼 수 있습니다. 성단·별 형성 영역·외계행성계는 각 카탈로그의 중심 또는 관측 위치에 표시합니다. 점의 크기와 색은 자료의 종류를 읽기 위한 표시입니다. 관측 자료가 드문 방향은 비어 있습니다.

| 자료 | 포함 범위 | 출처 |
| --- | --- | --- |
| 태양 근방 별 | Gaia GCNS 331,312개, 카탈로그 16·50·84백분위 거리와 은하 직교좌표 | [ESA Gaia GCNS 원본](https://cdsarc.cds.unistra.fr/viz-bin/cat/J/A%2BA/649/A6) |
| 산개성단 | 3,240개, 산개성단 분류와 문헌 교차 일치를 갖고 유의도가 5 이상인 항목 | [Gaia DR3 기반 Hunt & Reffert 성단 자료](https://cdsarc.cds.unistra.fr/viz-bin/cat/J/A%2BA/686/A42) |
| 구상성단 | 161개, Baumgardt & Vasiliev가 발표한 태양 거리와 표준 오차가 있는 항목 | [은하 구상성단 연구팀 자료](https://people.smp.uq.edu.au/HolgerBaumgardt/globular/parameter.html) |
| 별 형성 영역 | 168곳, VLBI 시차가 오차의 5배 이상인 항목. 거리 pc는 1,000 ÷ 시차 mas로 계산 | [BeSSeL·VERA 전파 시차 자료](https://cdsarc.cds.unistra.fr/viz-bin/cat/J/ApJ/885/131) |
| 외계행성계 | 공개 카탈로그에 거리와 좌표가 있는 4,837곳. 계의 위치와 확인된 행성 이름을 표시 | [NASA Exoplanet Archive](https://exoplanetarchive.ipac.caltech.edu/docs/pscp_about.html) |
| 펄서 | ATNF PSRCAT 2.9.0의 좌표와 30 kpc 이내 채택 거리를 반영한 4,371개. 자전 주기와 분산량이 있으면 상세 화면에 표시. 거리에는 시차, 문헌값, 거리 한계, 분산량 기반 YMW16 추정값이 포함됨 | [CSIRO ATNF 카탈로그](https://doi.org/10.25919/qkn0-vm25) |
| 백색왜성 후보 | 가이아 근방 별 중 카탈로그 확률 75% 이상. `J`로 후보만 표시하며, 상세 화면에는 공개된 순수 수소 대기 모형의 유효온도·질량 추정값과 오차를 표시 | [Gaia EDR3 백색왜성 카탈로그](https://doi.org/10.1093/mnras/stab2672) |
| 궁수자리 A* | GRAVITY 거리 8,277 ± 9 pc와 EHT ICRS 방향. EHT의 1.3 mm 관측 자료 | [ESO GRAVITY 논문](https://www.eso.org/public/archives/releases/sciencepapers/eso2119/eso2119b.pdf) · [ESO/EHT 관측 영상](https://www.eso.org/public/images/eso2208-eht-mwa/) |

궁수자리 A*를 열면 S성단 화면으로 들어갑니다. Gillessen et al. (2017)이 별의 위치와 시선속도를 맞춰 발표한 39개 별의 케플러 궤도 요소(장반경, 이심률, 기울기, 승교점, 근점 인수, 근점 통과 시각)를 그대로 사용하며, 같은 논문의 거리 8.32 kpc와 블랙홀 질량 428만 태양질량을 적용합니다. 장반경은 각초 단위 관측값을 이 거리로 AU로 바꿉니다. 블랙홀 그림자의 반지름은 이 질량의 비회전 블랙홀 값입니다. 중심에는 EHT 2017 관측 영상을 놓되 고리 지름 51.8 µas를 같은 거리에서 환산한 실제 크기로 배치합니다. 상세 화면에는 선택한 별의 블랙홀까지 거리, 궤도 속도, 다음 근점 통과 연도를 실시간으로 표시합니다. [Gillessen et al. (2017), VizieR J/ApJ/837/30](https://doi.org/10.3847/1538-4357/aa5c41) · [EHT Collaboration (2022)](https://doi.org/10.3847/2041-8213/ac6674) · [ESO/EHT 관측 영상](https://www.eso.org/public/images/eso2208-eht-mwa/)

별과 성단의 위치는 카탈로그의 기준 시점과 거리 오차를 따릅니다. 우리은하의 3D 밀도는 공개된 나선팔 적합식과 은하 중심 좌표를 사용합니다. 먼지 띠와 빛의 세부는 ESO가 공개한 R. Hurt의 외부 시점 재구성을 원반에 적용한 것입니다. 삼각형자리은하의 색과 세부 구조에는 ESO VST/OmegaCAM의 실제 관측 모자이크를 사용하며, 시선 방향 깊이는 3D 모델에서 추정합니다. [Reid et al. (2019), 표 2](https://doi.org/10.3847/1538-4357/ab4a11) · [우리은하 재구성 · NASA/JPL-Caltech/ESO/R. Hurt](https://www.eso.org/public/images/eso1339g/) · [삼각형자리은하 관측 · ESO](https://www.eso.org/public/images/eso1424a/)

우리은하 중심 팽대부는 VVV 적색군집성 관측에서 얻은 막대의 27도 방향, 축별 밀도 척도, 막대를 따라 달라지는 수직 두께를 사용합니다. 렌더링에는 관측 결과를 근사한 연속 밀도를 사용합니다. [Wegg & Gerhard (2013)](https://www.eso.org/public/archives/releases/sciencepapers/eso1339/eso1339a.pdf)

Gaia GCNS 근방 별은 J2016.0의 고유운동과 공개된 시선속도를 시뮬레이션 날짜에 맞춰 반영합니다. 시차가 8밀리초각보다 큰 Gaia DR3 항목을 원본 식별자로 대조한 뒤 유효한 속도와 오차가 있는 경우 채택합니다. 별 상세 정보에는 적용된 속도와 출처, 공개된 측정 오차를 표시합니다. 시선속도 자료가 없는 별은 관측된 접선 성분만 사용합니다. 이 계산은 기준 시점 전후 1,000년으로 제한한 직선 운동 근사입니다. [Gaia GCNS](https://doi.org/10.1051/0004-6361/202039498) · [Gaia DR3](https://doi.org/10.17876/gaia/dr.3/1)

근방 별의 밝기는 Gaia 관측 G등급을 카메라 거리에서의 상대 광량으로 변환한 뒤 화면에 맞춰 압축합니다. BP−RP는 화면 색조에 사용합니다. 관측에 포함된 소광은 그대로 두고 카메라 이동에 따른 먼지의 추가 소광은 계산하지 않습니다. [Gaia EDR3 광도 자료](https://gea.esac.esa.int/archive/documentation/GEDR3/Gaia_archive/chap_datamodel/sec_dm_main_tables/ssec_dm_gaia_source.html)

근방 Gaia 별을 표시할 때 히파르코스 보조층에서 일대일로 교차 식별되고 Gaia G등급이 확보된 중복 점을 제외합니다. 해당 별은 `HIP 12345` 형식으로도 검색할 수 있습니다. [Gaia DR3–Hipparcos-2 교차 식별표](https://doi.org/10.17876/gaia/dr.3/14)

은하 지도에서 쉼표와 마침표로 J2016.0 기준 100만 년씩 이동하고 `/`로 현재 시뮬레이션 날짜에 돌아갑니다. 최대 범위는 앞뒤 1,000만 년입니다. 장기 화면의 179,454개 별과 태양은 MWPotential2014의 원반·팽대부·암흑물질 헤일로 중력장에서 적분합니다. 화면에는 시선속도까지 확보한 근방 별만 표시합니다. 이 축대칭 모형은 개별 별 사이의 중력, 나선팔과 막대의 섭동을 생략합니다. [MWPotential2014](https://doi.org/10.1088/0067-0049/216/2/29) · [태양의 특이운동](https://doi.org/10.1111/j.1365-2966.2010.16253.x)

### 성운 가스와 좌표

성운 카탈로그 102개에 공개 출처를 연결했습니다. 좌표와 거리가 있는 88곳을 파섹 단위의 은하 좌표로 배치합니다. 27개에 체적 가스 렌더링을 적용했고, 게·석호·오메가·아령·오리온·고리·고양이 눈·거품·나선·장미·호문쿨루스 성운과 카시오페이아 A, SN 1006은 공개된 주요 구조의 폭을 적용해 은하 지도에서도 가스를 표시합니다. 미관측 깊이, 가스 밀도와 색은 렌더링을 위한 재구성입니다. [NASA 허블 성운 갤러리](https://science.nasa.gov/gallery/hubbles-nebulae/) · [NASA 오리온 성운 공개 폭](https://science.nasa.gov/image-article/apod-2025-november-13-orion-and-the-running-man/) · [NASA 고리 성운 형태와 공개 폭](https://science.nasa.gov/missions/hubble/nasas-hubble-space-telescope-reveals-the-ring-nebulas-true-shape/)

독수리 성운에서는 NASA/STScI가 공개한 창조의 기둥 네 구름의 3D 형상을 체적 밀도 격자로 변환해 렌더링합니다. 카시오페이아 A는 찬드라 VTK의 방출 구조 다섯 층, 제트, 중심 밀집 천체를 같은 체적 격자로 변환해 은하 지도와 근접 보기에서 사용합니다. 색과 중심 천체의 화면 크기는 자료의 구조를 구분하기 위한 시각화입니다. 게성운 근접 보기에서는 NASA가 찬드라 X선 관측으로 재구성한 펄서·원반·제트를 기본으로 표시합니다. 중심부 모델은 보기용 배율이며, `G`로 성운 전체의 가스 시각화와 전환할 수 있습니다. 카시오페이아 A는 `G`로 NASA가 공개한 3D 모델도 열 수 있습니다. `I`로 Webb 적외선 두 장, 허블 ACS 모자이크, 찬드라·허블·스피처 합성 영상을 넘겨 보고, `O`로 현재 사진의 원본 공개 페이지를 엽니다. [창조의 기둥](https://science.nasa.gov/3d-resources/pillars-of-creation/) · [게성운](https://science.nasa.gov/3d-resources/crab-nebula/) · [찬드라 3D 자료](https://www.chandra.harvard.edu/resources/illustrations/3d_files.html)

호문쿨루스 성운은 용골자리 성운 내부의 별도 대상으로, NASA·ESO가 공개한 두 엽의 3D 형상과 약 1광년 폭을 사용합니다. 두 엽의 축은 관측 위치각 312도와 시선 기울기 42도에 맞춥니다. 축을 중심으로 한 회전과 색은 시각화입니다. [NASA SVS](https://svs.gsfc.nasa.gov/11568) · [공개 위치각과 시선 기울기](https://academic.oup.com/mnras/article/420/3/2064/978234)

SN 1006 초신성 잔해는 찬드라 X선 자료에 맞춘 전체 분출물 모형을 사용하며, 잔해 전체의 약 60광년 폭은 화면 배율 기준입니다. 근접 보기에서 G를 누르면 공개된 바깥 충격파 구간으로 전환합니다. 인쇄용 절단면을 제거했으며, 분출물과 충격파는 공개 모형의 원점과 배율이 달라 별도 보기에서 표시합니다. [찬드라 모형](https://www.chandra.si.edu/deadstar/sn1006.html) · [NASA 허블의 잔해 폭](https://science.nasa.gov/asset/hubble/sn-1006-supernova-remnant-hubble/)

### 국부 우주와 항성계

- 외부 은하 6개의 나선형 또는 타원형 구조를 구경할 수 있습니다. 은하 내부의 빛 분포는 공개된 형태에 따른 재구성입니다. Cosmicflows-4의 은하·은하군 위치 38,053개와, 공개 거리로 배치한 처녀자리 81개 및 화로자리 41개 은하 표본을 사용합니다. [Cosmicflows-4](https://doi.org/10.26093/cds/vizier.19440094) · [처녀자리은하단](https://cdsarc.cds.unistra.fr/viz-bin/cat/J/ApJ/655/144) · [화로자리은하단](https://doi.org/10.1088/0004-637X/694/1/556)
- NASA Exoplanet Archive에서 항성계 4,850곳과 행성 6,454개의 자료를 사용합니다. 831개는 공개된 항성 질량과 장반경 또는 공전 주기로 누락된 궤도 요소를 이체 케플러 법칙으로 추정합니다. 반지름이 없거나 한계값만 공개된 51개는 궤도만 표시합니다. 중심별의 반지름이 없는 항성계 307곳에서도 행성의 궤도를 탐색할 수 있습니다. 행성 4,818개는 관측자 시선 기준의 공개 궤도 경사각을 반영합니다. 화면에서는 궤도 교점의 방향을 공통 축에 맞춥니다. 839개는 같은 공개 해의 통과 시각·주기·이심률로 위상을 계산합니다. 경사각이 있는 경우 통과 시각에 하늘에 투영된 행성과 항성 중심의 거리가 최소가 되는 위치를 사용합니다. 경사각이 없으면 공전면을 옆에서 본다고 가정하며, 통과 시각 변동을 보고한 행성은 예시 위상을 사용합니다. 관측소에서의 도착 시각 정밀 재현에는 시계와 광행시간 보정이 추가로 필요합니다. 행성 표면은 일반화한 모델로 표시합니다. [NASA Exoplanet Archive](https://exoplanetarchive.ipac.caltech.edu/docs/API_PS_columns.html)

안드로메다은하는 ESA/Hubble의 DSS2 광학 모자이크를 공개 좌표, 시야각, 북쪽 방향에 맞춰 3D 원반의 빛 분포에 투영합니다. 측면 두께와 관측으로 깊이가 결정되지 않는 부분에는 재구성 모델을 사용합니다. 이미지 제공 ESA/Hubble & Digitized Sky Survey 2. Acknowledgment: Davide De Martin (ESA/Hubble). [관측 영상과 좌표](https://esahubble.org/images/heic1112f/)

안드로메다 위성은하 M32(NGC 221)와 M110(NGC 205)은 SIMBAD ICRS 좌표, NASA Hubble 카탈로그 거리, NASA 관측 가이드의 광학 시직경을 사용합니다. 시선 깊이와 내부 빛 분포는 타원은하 모델입니다. M31의 DSS2 원본에는 두 위성은하의 투영 영상도 포함되어 있습니다. [NASA M32](https://science.nasa.gov/mission/hubble/science/explore-the-night-sky/hubble-messier-catalog/messier-32/) · [NASA M110](https://science.nasa.gov/mission/hubble/science/explore-the-night-sky/hubble-messier-catalog/messier-110/) · [NASA 관측 가이드](https://science.nasa.gov/wp-content/uploads/2023/09/Astrophotography_Guide.pdf#page=179)

## 실제 비율과 물리 모델

외계행성의 낮과 밤은 항성 방향에 맞춰 표시합니다. 카탈로그가 광도 값을 제공한 항성계 4,545곳에서는 해당 값과 궤도상 거리로 입사 복사량을 추정합니다. 광도가 비어 있으면 반지름과 유효온도를 사용합니다. 화면 밝기에는 노출 보정과 공통 반사율을 적용합니다. [NASA Exoplanet Archive 복사량 계산](https://exoplanetarchive.ipac.caltech.edu/docs/pscp_calc.html)

기본 모드에서 1 AU는 149,597,870.7 km이며 천체의 크기, 고리, 위성 거리에도 같은 배율을 적용합니다. 근접 관찰에서는 카메라 주변의 좌표를 따로 계산해 먼 곳에 있는 소행성 표면의 정밀도를 유지합니다. 확대 보기에서는 천체 크기와 위성 거리를 키우고 어두운 표면을 밝게 표시합니다. 기본 시간은 실행 순간의 실제 UTC에서 시작합니다.

- 행성 및 달의 장기 궤도력에는 DE440s를 사용합니다. 화성부터 해왕성까지의 행성 중심, 명왕성, 주요 위성 및 소행성의 추가 데이터는 2020년 1월 1일~2040년 1월 1일을 대상으로 준비했습니다. 베누는 Horizons의 위치·속도 표에서 보간합니다. 데이터 범위를 벗어나면 질량중심의 위치 또는 근사 궤도를 사용하며 관찰 화면에 자료 출처를 표시합니다. [JPL DE440](https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/planets/de440_and_de441.pdf) · [NAIF 위성 궤도력](https://naif.jpl.nasa.gov/pub/naif/generic_kernels/spk/satellites/) · [JPL Horizons](https://ssd.jpl.nasa.gov/horizons/manual.html)
- 태양의 평균 일조량은 1 AU에서 1,361 W/m²를 사용합니다. 화면에는 고정 노출과 화면용 밝기 변환을 적용합니다. 관찰 화면의 중력은 천체의 질량 또는 중력 상수와 기준 반지름으로 구한 표면값입니다. [IAU 2015 Resolution B3](https://www.iau.org/static/resolutions/IAU2015_English.pdf)
- 탐사선 궤도는 궤도력에 따라 움직이는 천체의 뉴턴 중력을 수치 적분합니다. 표면 접촉은 천체의 자세에 맞춰 회전한 관측 지형(DSK 형상 커널, 고도 격자, 형상 메시)을 사용하고, 지형 자료가 없는 천체는 기준 타원체를 사용합니다. 대기 저항과 추력은 포함하지 않습니다.
- 궤도선은 선분마다 화면 공간의 띠로 넓혀 그리고 가장자리를 한 픽셀에 걸쳐 흐리게 처리해 계단 현상을 없앱니다. 선 두께는 1080p 기준 픽셀로 정하고 창 높이에 비례해 키우므로 4K에서도 같은 굵기로 보이며, 동적 해상도로 렌더링 배율이 바뀌어도 유지됩니다. 렌더링은 OpenGL 지오메트리 셰이더를 사용합니다.
- 태양계의 검은 하늘에 NASA SVS의 4K 은하좌표 전천도를 입힙니다. 가까운 별은 Hipparcos의 방향·시차·V 등급과 B−V 색지수를 사용하고, 밝기가 확인된 외계행성 모항성은 NASA Exoplanet Archive 자료도 사용합니다. 태양계 지도에서 `H`로 오리온·장미·게·고리·아령·나선·고양이 눈 성운 방향을 차례로 볼 수 있습니다. 성운은 공개 중심 좌표와 거리·폭에 배치하며 가스 깊이는 3D 재구성입니다. [NASA SVS 전천도 · ESA/Gaia/DPAC](https://svs.gsfc.nasa.gov/4851/) · [ESA Hipparcos](https://cdsarc.cds.unistra.fr/viz-bin/cat/I/239) · [NASA Exoplanet Archive](https://exoplanetarchive.ipac.caltech.edu/docs/API_PS_columns.html)

데이터 기준:

- NASA/JPL Planetary Physical Parameters: https://ssd.jpl.nasa.gov/planets/phys_par.html
- NASA/JPL Approximate Positions of the Planets: https://ssd.jpl.nasa.gov/planets/approx_pos.html
- NASA/JPL planetary texture maps: https://maps.jpl.nasa.gov/
- NASA Sun Facts: https://science.nasa.gov/sun/facts/
- NASA Sunspots: https://science.nasa.gov/sun/sunspots/
- NASA Blue Marble Next Generation: https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/base-topography-bathymetry/
- NASA Earth at Night maps: https://science.nasa.gov/earth/earth-observatory/earth-at-night/maps/
- NASA Visible Earth Blue Marble Clouds: https://visibleearth.nasa.gov/images/57747/blue-marble-clouds
- NASA Photojournal Jupiter Cylindrical Map: https://science.nasa.gov/photojournal/cassinis-best-maps-of-jupiter-cylindrical-map/
- NASA Photojournal Venus Colorized Clouds: https://science.nasa.gov/photojournal/venus-colorized-clouds/
- NASA Photojournal Saturn in Color: https://science.nasa.gov/photojournal/saturn-in-color/
- NASA Photojournal Uranus Final Image: https://science.nasa.gov/photojournal/uranus-final-image/
- NASA Photojournal Neptune True Color of Clouds: https://science.nasa.gov/photojournal/neptune-true-color-of-clouds/
- NASA Bennu Mosaic: https://science.nasa.gov/resource/bennu-mosaic/
- NASA SDO Sun image: https://science.nasa.gov/photojournal/image-of-sun-from-nasas-solar-dynamics-observatory/

## 관측 자료 출처와 범위

- 8개 행성과 주요 위성의 기준 형상은 [JPL NAIF pck00011](https://naif.jpl.nasa.gov/pub/naif/generic_kernels/pck/pck00011.tpc)의 반지름으로 구성합니다.
- 엔셀라두스 표면은 카시니 입체 사진에서 산출한 JPL 형상 커널을 2,048 × 1,024 반지름 격자로 변환하고 USGS의 110 m급 관측 모자이크를 입힙니다. `python scripts/build_enceladus_surface.py`로 자료를 다시 만들 수 있습니다. [JPL 형상 커널](https://naif.jpl.nasa.gov/pub/naif/CASSINI/misc/enceladus_park2023/) · [USGS 카시니 모자이크](https://astrogeology.usgs.gov/search/map/enceladus_cassini_global_mosaic_110m)
- 명왕성과 카론의 지형은 USGS가 공개한 New Horizons 전역 고도 모델(300 m/픽셀, Schenk et al. 2018)을 명왕성 4096×2048, 카론 2048×1024 격자로 줄여 사용합니다. 탐사선이 보지 못한 남반구는 기준 반지름(명왕성 1,188.3 km, 카론 606.0 km)으로 채우고 관측 지형과 부드럽게 잇습니다. `python scripts/build_pluto_charon_surfaces.py`로 다시 만들 수 있으며, 원본 GeoTIFF를 이미 받았다면 명왕성, 카론 순서로 경로를 인자로 넘깁니다. [USGS 명왕성 고도 모델](https://planetarymaps.usgs.gov/mosaic/Pluto_NewHorizons_Global_DEM_300m_Jul2017_16bit.tif) · [USGS 카론 고도 모델](https://planetarymaps.usgs.gov/mosaic/Charon_NewHorizons_Global_DEM_300m_Jul2017_16bit.tif)
- 트리톤 표면 지도는 USGS의 보이저 2 GeoTIFF를 원본 크기로 JPEG 변환한 것입니다. 원본의 미관측 영역 채움을 유지합니다. [USGS 보이저 2 모자이크](https://astrogeology.usgs.gov/search/map/triton_voyager_2_global_color_mosaic_600m)
- 수성의 지형과 탐사선 충돌은 메신저 MDIS 고도 자료를 16픽셀/도로 평균한 격자를 사용합니다. `python scripts/build_mercury_surface.py`로 다시 만들 수 있습니다. [USGS 메신저 고도 자료](https://astrogeology.usgs.gov/search/map/mercury_messenger_global_dem_665m)
- 금성의 `V` 레이더 보기와 탐사선 충돌에는 마젤란 전역 고도 격자를 사용합니다. 관측값이 없는 곳의 표면에는 기준 반지름 6,051.8 km를 적용합니다. `python scripts/build_venus_surface.py`로 자료를 다시 만들 수 있습니다. [USGS 마젤란 고도 자료](https://astrogeology.usgs.gov/search/map/venus_magellan_global_topography_4641m)
- 지구 지형은 NOAA ETOPO 2022 빙상 표면 고도 자료의 4분각 표본을 사용합니다. 대양 수면은 기준 타원체에 놓고, 지오이드와 타원체 사이의 국지적 높이 차이는 생략합니다. `python scripts/build_earth_surface.py`로 자료를 다시 만들 수 있습니다. [NOAA ETOPO 2022](https://www.ncei.noaa.gov/products/etopo-global-relief-model)
- 세레스와 베스타 탐사선 충돌은 돈 탐사선의 전역 형상 커널을 사용합니다. 화면 모델은 같은 커널에서 반지름을 표본화하고 촬영 모자이크를 입힙니다. `python scripts/build_dawn_surfaces.py`로 다시 만들 수 있습니다. [NASA/JPL 돈 형상 커널](https://naif.jpl.nasa.gov/pub/naif/DAWN/kernels/dsk/) · [NASA PDS 세레스 모자이크](https://pds.nasa.gov/ds-view/pds/viewProfile.jsp?dsid=DAWN-A-FC2-5-CERESMOSAIC-V1.0) · [NASA Vesta Trek](https://trek.nasa.gov/tiles/apidoc/trekAPI.html?body=vesta)
- 수성의 전역 흑백 모자이크는 MESSENGER MDIS 관측 자료를 사용합니다. [NASA MESSENGER](https://science.nasa.gov/photojournal/100-coverage/) · [전역 지도 다운로드](https://commons.wikimedia.org/wiki/File:Mercury_-_complete_mono_basemap_2500mpp_equirectangular.png)
- 지구, 화성, 달, 이오, 가니메데에 8192×4096 표면 지도를 사용합니다. 화성 MOLA 반지름과 달 LOLA 고도는 근거리에서 768×384 메시로 표시합니다. 다른 구체는 근거리에서 384×192 메시를 사용합니다. [NASA Blue Marble](https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/base-topography-bathymetry/) · [화성 Viking 지도](https://mars.asu.edu/data/mdim_color/) · [NASA PDS MOLA](https://pds-geosciences.wustl.edu/missions/mgs/megdr.html) · [NASA CGI Moon Kit](https://svs.gsfc.nasa.gov/4720/) · [USGS 목성 위성 지도](https://astrogeology.usgs.gov/search/map/jupiter-voyager-and-galileo-global-mosaics)
- 금성의 2880×1440 구름 지도는 JAXA Akatsuki UVI 365nm 관측의 명암을 합성한 것입니다. 구름은 가시광에 가까운 색으로 표시하며 자료가 없는 부분은 중립적인 구름 색으로 처리합니다. Magellan 레이더 지도로 전환할 수 있습니다. 명왕성은 New Horizons 색상 모자이크를 그리며 미관측 남극은 주변 색으로 채웁니다. [Akatsuki UVI](https://darts.isas.jaxa.jp/doi/vco/vco-00016.html) · [Magellan 지도](https://science.nasa.gov/3d-resources/venus/) · [New Horizons 모자이크](https://science.nasa.gov/resource/pluto-global-color-map/)
- 토성은 2011년 8월 카시니 ISS 가시광 RGB 지도를 3600×1800 텍스처로 사용합니다. 고리에 가려진 띠와 미관측 극지에는 인접한 관측 위도의 평균색이 이어집니다. [NASA PDS 카시니 ISS 지도](https://doi.org/10.17189/rkkb-6y30)
- 목성·천왕성·해왕성의 대기 지도는 각각 2025년·2024년·2018년 Hubble WFC3/UVIS OPAL 합성본을 사용합니다. 필터가 일부 누락된 관측 영역을 걸러내고, 천왕성의 색은 보이저 2호 실제색 사진을 기준으로 맞춥니다. OPAL 제공자 NASA, ESA, A. A. Simon, M. H. Wong. Simon et al. (2015), Wong et al. (2020), DOI `10.17909/T9G593`. [MAST OPAL](https://archive.stsci.edu/hlsp/opal) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · [NASA 보이저 2호 실제색 사진](https://science.nasa.gov/photojournal/uranus-in-true-and-false-color/)
- 토성의 C·B·A 고리 색과 무늬는 Cassini 자연색 사진을 반지름에 맞춰 입혔습니다. 고리의 투명도와 사진 범위 밖의 D·F 고리 색은 시각화 값입니다. 고리 위의 토성 그림자는 태양 방향과 토성의 편평도를 반영합니다. [Cassini 자연색 모자이크](https://science.nasa.gov/resource/panoramic-rings/) · [Cassini 고리 치수](https://science.nasa.gov/wp-content/uploads/2023/09/cassini.pdf)
- 타이탄을 선택하고 `V`를 누르면 카시니 ISS의 938 nm 근적외선 지도가 표시됩니다. 지형 높이는 카시니 레이더 관측을 보간한 GTDR 표고 자료를 사용합니다. [NASA 표면 지도 PIA22770](https://science.nasa.gov/photojournal/titan-mosaic-the-surface-under-the-haze/) · [USGS GTDR 자료](https://astrogeology.usgs.gov/search/map/titan_cassini_gtdr_data)
- 아로코트의 3D 형상과 자전은 뉴호라이즌스 관측 자료를 사용합니다. 아로코트를 선택한 뒤 `V`를 누르면 2019년 1월 1일 05:26 UTC에 탐사선이 바라본 방향으로 이동합니다. 카메라 거리는 앱의 확대 설정을 따르며 `T`를 누르면 현재 시각으로 돌아갑니다. [NASA PDS 형상](https://pds.nasa.gov/ds-view/pds/viewCollection.jsp?identifier=urn%3Anasa%3Apds%3Anh_derived%3Aarrokoth_shapemodel_porter2024) · [NASA MVIC 사진](https://science.nasa.gov/resource/kuiper-belt-object-arrokoth-2014-mu69/)
- 아로코트의 표면 밝기는 LORRI 관측에 맞춘 전역 반사 함수로 계산합니다. 공개 표의 위상각 사이에서는 계수를 선형 보간하고, 32.6°를 넘으면 마지막 계수를 유지합니다. [Hofgartner 외, 표 1 및 3절](https://arxiv.org/pdf/2003.01224)
- 디디모스와 디모르포스는 DART 충돌 전 형상, 위치, 자전 자세를 사용합니다. 해당 자료의 표시 범위 밖에서 천체를 선택하면 2022년 9월 26일 23:00 UTC로 이동합니다. [NASA DART SPICE 아카이브](https://naif.jpl.nasa.gov/pub/naif/pds/pds4/dart/dart_spice/document/spiceds_v002.html)
- 목성·천왕성·해왕성은 관측 반지름과 광학 깊이가 공개된 주요 고리를 원형 띠로 표현합니다. 띠의 세로 두께, 이심률, 고리 아크의 개별 모양은 단순화했습니다. [NASA 목성 고리](https://nssdc.gsfc.nasa.gov/planetary/factsheet/jupringfact.html) · [NASA PDS 천왕성 고리](https://pds-rings.seti.org/uranus/uranus_rings_table.html) · [NASA 해왕성 고리](https://nssdc.gsfc.nasa.gov/planetary/factsheet/nepringfact.html)
- 세레스는 NASA VTAD 모델을, Vesta·Eros·Gaspra는 NASA Eyes의 개별 모델을 사용합니다. 베누는 OSIRIS-REx OLA v20 형상을 실시간 렌더링용으로 줄인 Galaxy 메시와 NASA OCAMS 전역 모자이크를 사용합니다. [NASA 세레스 모델](https://science.nasa.gov/resource/ceres-3d-model/) · [NASA Eyes](https://eyes.nasa.gov/) · [NASA 베누 모델·지도](https://svs.gsfc.nasa.gov/5069/) · [Galaxy 메시 출처](https://galaxy.adrianguichard.dev/sources/)
- 이토카와와 루테티아는 근접 관찰에 NASA PDS 원본의 전체 삼각형(각각 3,145,727면과 3,145,728면)을 사용합니다. 멀리서는 49,151면과 2,962면의 공개 메시를 사용합니다. 고해상도 원본은 `PYTHONPATH=src`를 설정한 환경에서 `python scripts/build_pds_plate_mesh.py 원본.obj 출력_full.bam 반지름_km`으로 다시 변환할 수 있습니다. 기준 반지름은 각각 0.165 km와 49 km입니다. [이토카와 원본](https://sbn.psi.edu/pds/shape-models/files/itokawa/ver512q.tab.obj) · [루테티아 원본](https://sbn.psi.edu/pds/shape-models/files/lutetia/lutetia_003m_cart.obj)
- 이토카와의 자전축과 기준 위상은 하야부사 임무의 Gaskell SPICE 모델에서 계산합니다. 관찰 패널에서 AMICA 사진을 확인할 수 있습니다. [임무 자세 커널](https://naif.jpl.nasa.gov/pub/naif/pds/data/hay-a-spice-6-v1.0/haysp_1000/data/pck/itokawa_gaskell_n3.tpc) · [AMICA 관측 사진](https://science.nasa.gov/image-article/apod-2026-june-30-unusually-smooth-sections-of-asteroid-itokawa/)
- Ida와 Mathilde는 NASA PDS에 수록된 P. C. Thomas 팀의 광학 형상 모델을 Galaxy에서 변환한 GLB로 사용합니다. Ida의 지도는 Galileo SSI 영상으로 만든 P. Stooke의 모자이크입니다. Mathilde는 전역 반사율 지도가 없어 균일한 표면색을 사용하며, 원본 형상에서도 미관측 면의 상당 부분은 구면으로 근사합니다. [NASA PDS 광학 형상 모델](https://sbn.psi.edu/pds/resource/oshape.html) · [Galaxy 변환 및 출처](https://galaxy.adrianguichard.dev/sources/)
- 소행성 메시의 크기는 관측된 장축에 맞췄습니다. 베누는 OSIRIS-REx가 측정한 564.73 m를 사용합니다. [OSIRIS-REx 베누 형상](https://pmc.ncbi.nlm.nih.gov/articles/PMC6557581/) · [Dawn 베스타 치수](https://www.dlr.de/en/kn/multimedia/more-publications/2012_dlrmagazin-135-intelligenz-auf-raedern_en.pdf/%40%40download/file) · [탐사선이 방문한 소천체 치수](https://science.nasa.gov/wp-content/uploads/2023/04/Planetary_DS.pdf)

관측 해상도와 탐사 범위에 따라 지형 및 외관의 상세도가 다릅니다. 소행성 형상은 실시간용 메시로 단순화했고 일부 위성은 기준 타원체로 표시합니다. 대기는 관측 당시의 지도를 바람장으로 이동시키며, 표면 반사 특성과 대기 산란에는 단순화한 조명 모델을 사용합니다. 천체 위치는 궤도력의 기하학적 위치이며 관찰자의 광행차와 광행시간을 생략합니다.

### 위성과 혜성의 세부 자료

미마스의 근접 관찰에는 NASA VTAD가 공개한 지형 메시와 모델의 표면 텍스처를 사용합니다. [NASA 미마스 3D 모델](https://science.nasa.gov/resource/mimas-3d-model/)

판과 아틀라스는 카시니 ISS에서 산출한 NASA PDS 형상 메시를 사용합니다. 궤도는 JPL SAT415, 방향은 NAIF IAU 회전 모델을 따릅니다. 표면은 단색으로 조명하고, 카시니 근접 사진은 관찰 화면에서 따로 표시합니다. [NASA PDS 소형 위성 형상](https://sbn.psi.edu/pds/resource/saturnsatshapes.html) · [JPL 위성 궤도력](https://ssd.jpl.nasa.gov/sats/ephem/)

다프니스는 카시니 ISS 형상과 NAIF의 SAT393 전용 궤도력을 사용합니다. 현재 궤도에서 토성을 향하는 방향을 기준으로 동주기 회전을 계산하고, 킬러 간극에는 NASA PDS의 평균 안쪽·바깥쪽 경계를 적용합니다. [다프니스 형상 설명](https://sbnarchive.psi.edu/pds4/cassini/saturn_satellite_shape_models_V1_0/document/daphnis_document.pdf) · [NASA PDS 고리 경계](https://pds-rings.seti.org/saturn/saturn_tables.html)

야누스와 에피메테우스는 카시니 ISS 기반 NASA PDS 형상을 사용합니다. 2020~2040년 JPL SAT415 발췌본에 두 위성의 궤도 교환이 포함됩니다. [NASA PDS 형상 자료](https://sbn.psi.edu/pds/resource/saturnsatshapes.html) · [NASA 공동 궤도 관측](https://www.jpl.nasa.gov/images/pia08348-janus-epimetheus-swing/)

프로메테우스와 판도라는 카시니 ISS 관측 기반 NASA PDS 메시와 JPL SAT415 궤도력을 사용하며, 관찰 화면에 각각 PIA17207과 PIA21055을 표시합니다. [NASA PDS 형상 자료](https://sbn.psi.edu/pds/resource/saturnsatshapes.html) · [카시니 F고리 관측](https://www.jpl.nasa.gov/images/pia07653-close-to-the-shepherd-moons/)

헬레네는 디오네를 앞서고, 텔레스토와 칼립소는 테티스의 앞과 뒤에서 토성을 돕니다. 주행 위치는 JPL SAT441, 표면 형상은 카시니 ISS 기반 NASA PDS 메시를 사용합니다. [JPL 위성 궤도 요소](https://ssd.jpl.nasa.gov/sats/elem/) · [NASA PDS 형상 자료](https://sbn.psi.edu/pds/resource/saturnsatshapes.html)

포이베와 미마스는 카시니 관측에서 산출한 NASA PDS Gaskell Q64 형상을 사용합니다. 포이베의 역행 위치는 JPL SAT441로 계산하며 근접 사진 PIA18411을 표시합니다. 미마스는 카시니·보이저 모자이크 PIA14926을 형상 위에 입힙니다. [포이베 형상](https://sbn.psi.edu/pds/resource/phoebeshape.html) · [미마스 형상](https://sbn.psi.edu/pds/resource/mimasshape.html) · [미마스 모자이크](https://science.nasa.gov/resource/map-of-mimas-june-2012-unannotated/)

포이베 표면은 카시니 ISS PDS 단순 원통 모자이크(COISS_3001, 233m/픽셀)를 사용합니다. 모자이크에 자료가 없는 곳은 관측값의 중앙 밝기로 단색 처리합니다. [NASA PDS 모자이크](https://planetarydata.jpl.nasa.gov/img/data/carto/coiss_3001/data/images/SP_1M_0_0_SIMP.IMG) · [NASA 지도 설명](https://science.nasa.gov/photojournal/map-of-phoebe-december-2005/)

레아의 NAIF 기준 타원체에는 카시니·보이저 USGS 전역 지도를 입힙니다. 레아 관찰 중 `V`를 누르면 2013년 3월 9일 18:17:26 UTC의 R4 최근접 시점으로 이동합니다. 카메라의 위치는 JPL Horizons에서 카시니(`-82`)를 레아 중심(`500@605`) 기준으로 조회한 ECLIPJ2000 기하 벡터를 사용합니다. `T`는 현재 시각으로 돌아갑니다. 참고 패널의 PIA14660은 같은 근접 비행에서 촬영한 별도의 이미지입니다. [USGS 레아 지도](https://astrogeology.usgs.gov/search/map/rhea_cassini_voyager_global_mosaic_417m) · [카시니 최종 임무 보고서](https://pds-rings.seti.org/cassini/report/Cassini%20Final%20Report%20-%20Volume%201%20-%20INMS.pdf#page=67) · [JPL Horizons](https://ssd.jpl.nasa.gov/horizons/) · [PIA14660](https://science.nasa.gov/photojournal/goodbye-to-rhea/)

히페리온의 입체 형상과 지형 그림자는 카시니 ISS 관측으로 만든 NASA PDS의 29,268면 메시를 사용합니다. 형상 좌표계는 2005년 9월 26일 근접 비행에서 관측한 회전을 기준으로 합니다. 앱은 이 형상을 고정된 자세와 균일한 표면 반사율로 표시합니다. PDS가 보고한 형상의 상대 오차는 관측이 가장 좋은 지역에서 1 km 미만이며 반대쪽은 최대 6 km입니다. 관찰 패널에는 카시니 색상 강조 사진 PIA07740을 표시합니다. [NASA PDS 히페리온 모델 설명](https://sbnarchive.psi.edu/pds4/cassini/saturn_satellite_shape_models_V1_0/document/hyperion_document.pdf) · [카시니 PIA07740](https://science.nasa.gov/photojournal/odd-world/)

히페리온 관찰 중 `V`를 누르면 카시니 H1 관측 시각인 2005년 9월 26일 02:24:47 UTC에 시뮬레이션을 멈추고, 히페리온 중심에서 약 604.604 km 떨어진 카시니 위치로 이동합니다. 이 위치는 JPL Horizons에서 카시니(`-82`)를 히페리온 중심(`500@607`) 기준으로 조회한 ECLIPJ2000 기하 벡터입니다. `T`는 현재 시각으로 돌아갑니다. [JPL Horizons](https://ssd.jpl.nasa.gov/horizons/)

천왕성의 주요 위성 다섯 개는 JPL/USGS가 제공한 보이저 2호 1440×720 표면 모자이크와 URA111 궤도력을 사용합니다. 미관측부는 위성별 관측값의 중앙 밝기로 단색 처리합니다. [JPL/USGS 천왕성계 모자이크](https://maps.jpl.nasa.gov/tmaps/uranus.html) · [JPL 위성 물리 자료](https://ssd.jpl.nasa.gov/sats/phys_par/)

디오네와 테티스는 NASA PDS Gaskell Q64 지형(각 49,152개 삼각면)에 좌표가 등록된 표면 모자이크를 입힙니다. [디오네 형상](https://sbn.psi.edu/pds/resource/dioneshape.html) · [테티스 형상](https://sbn.psi.edu/pds/resource/tethysshape.html)

혜성 67P/추류모프–게라시멘코는 로제타 관측 기반 NASA PDS 핵 형상과 JPL Horizons SPK(2020~2040)를 사용합니다. 가까이에서는 199,452개 면의 로제타 지형 메시를 사용하고, 멀리에서는 5,678개 면의 메시로 전환합니다. 탐사선 충돌은 고해상도 지형을 기준으로 계산합니다. 탐사선이 67P 표면에 닿으면 같은 지형 메시로 태양 중심 방향의 가림을 계산해 HUD에 표시합니다. 67P 관찰 중에는 고해상도 핵 메시를 태양 방향에서 1024×1024 깊이 맵으로 렌더링해 다른 지형이 가린 표면의 직사광을 줄입니다. 태양은 그림자 계산에서 평행광으로 근사합니다. 에로스, 포보스, 데이모스와 카시니 지형 메시가 있는 토성 위성에서도 같은 그림자 계산을 적용합니다. 세레스·베스타의 Dawn 고도 모델과 엔셀라두스의 고도 모델도 이 계산에 사용합니다. 달·수성·화성 및 금성 레이더 보기에서도 관측 지형으로 그림자를 계산합니다. 지구는 ETOPO 지형이 가리는 직사광을 지표와 해수면 반사에 적용합니다. 표면 밝기는 로제타 VIRTIS-M의 550 nm 평균 기하 반사율 6.2%와 두 구간 위상각 감광 계수를 적용합니다. SHAP7 구역과 대응되는 면에는 OSIRIS의 649 nm 관측 대비를 550 nm 전역 평균에 근사 적용합니다. Hapi는 16% 밝게, Apis와 Seth는 보고된 8–10% 감소의 중간값인 9% 어둡게 처리합니다. Apis 구역 코드는 공개 지도 Fig. 2의 경도 −163°, 위도 +4° 부근을 SHAP7 면과 대조해 확인했습니다. 나머지 표면은 전역 평균을 사용합니다. [67P 좌표 지도](https://www.hou.usra.edu/meetings/lpsc2020/pdf/1289.pdf#page=2) [OSIRIS 반사율 연구](https://doi.org/10.1051/0004-6361/201525901) 67P 관찰 화면에서 Y를 누르면 SHAP7 지형 구역을 표시색으로 구분합니다. 두 해상도의 메시 모두에 공개 구역도를 대응시켰고, 원본과 대응된 삼각형 중심 사이 거리가 35 m를 넘는 면은 회색으로 표시합니다. [Thomas 외의 SHAP7 구역도](https://doi.org/10.17632/2845znt54k.1) [VIRTIS-M 광도 연구](https://doi.org/10.1051/0004-6361/201526307) 핵을 선택하고 V를 누르면 2015년 8월 13일 관측 시점으로 이동하며, T는 현재 시각으로 돌아갑니다. 로제타 자세 커널의 범위 안에서는 관측 기반 자전을 적용하고, 범위 밖에서는 핵 자세를 고정합니다. 코마와 꼬리는 표시하지 않습니다. [로제타 SPICE 커널](https://naif.jpl.nasa.gov/pub/naif/ROSETTA/kernels/mk/ROS_OPS.TM) [NASA PDS 형상 자료](https://data.nasa.gov/dataset/shape-models-of-67p-churyumov-gerasimenko-v2-0-10b1a) · [JPL Horizons](https://ssd.jpl.nasa.gov/horizons/)

## 대기와 태양의 시간 변화

- 금성은 고체 표면과 별개로 구름층이 약 4.5일에 한 바퀴 도는 초회전을 적용합니다. 레이더 보기의 표면 무늬는 고체와 함께 회전합니다. 지구는 무역풍과 중위도 편서풍을 단순화해 구름층에 적용합니다. [NASA 금성 구름 관측](https://science.nasa.gov/photojournal/venus-from-mariner-10/) · [NOAA 지구 대기 순환](https://www.noaa.gov/jetstream/global/global-atmospheric-circulations)
- 화성은 Mars24의 계절 계산을 바탕으로 얼음구름과 먼지의 농도를 바꿉니다. 거대행성 네 곳은 위도별 바람의 방향과 속도를 근사해 관측 지도의 구름 무늬를 이동시킵니다. 토성 구름층에는 태양 방향에 따라 고리 그림자가 드리워집니다. 관찰 모드에서는 선택한 천체 표면과 고리를 볼 수 있도록 카메라 노출을 조정합니다. [NASA Mars24](https://www.giss.nasa.gov/tools/mars24/help/algorithm.html) · [화성 얼음구름 관측](https://ntrs.nasa.gov/api/citations/20240003611/downloads/JGR%20Planets%20-%202023%20-%20Khayat.pdf) · [거대행성 제트 관측](https://ntrs.nasa.gov/api/citations/20220004467/downloads/Simon.giantplanet.STI%20Reprint.pdf?attachment=true)
- 태양은 2026년 9월 13일 SDO/HMI 연속광 관측을 당시 보이던 면에 투영합니다. 관측되지 않은 면은 평균 밝기로 채우고, 위도별 자전 차이와 약 10분 단위로 변하는 입상 질감은 시뮬레이션으로 표현합니다. [SDO/HMI 자료](https://umbra.nascom.nasa.gov/index.html/images.html) · [NASA·ESA 태양 차등 자전](https://soho.nascom.nasa.gov/explore/lessons/diffrot9_12.html)

날씨는 관측 지도를 단순화한 바람장으로 이동시키는 시각화입니다. 같은 구름 사진을 계속 늘이지 않도록 관측 지도를 부드럽게 섞으며, 날짜별 구름 위치나 실시간 기상 상태는 근사할 수 없습니다.

## 관측 자산 다시 받기

```powershell
python -m pip install astropy netCDF4
python scripts/fetch_nasa_surfaces.py
python -m pip install jplephem
python scripts/fetch_ephemeris.py
python scripts/fetch_star_catalog.py
python scripts/fetch_hipparcos_crossmatch.py
python scripts/fetch_galaxy.py
python scripts/fetch_star_motion.py
python scripts/fetch_planet_systems.py
python scripts/fetch_deep_sky.py
python scripts/fetch_nebulae.py
python scripts/fetch_galactic_center.py
```

그 밖의 자료는 다음 스크립트로 다시 받습니다.

```powershell
python scripts/fetch_textures.py
python scripts/fetch_asteroid_models.py
python scripts/fetch_solar_sky.py
python scripts/fetch_solar_hosts.py
python scripts/fetch_gaia_dr4.py
```

창조의 기둥 체적 격자를 다시 생성하려면 SciPy가 설치된 Python에서 `python scripts/fetch_pillars.py`를 실행합니다. 카시오페이아 A와 호문쿨루스 성운 볼륨은 `voxelize_cassiopeia.py`, `voxelize_homunculus.py`로 다시 만듭니다.

지형 격자는 원본을 받은 뒤 `build_earth_surface.py`, `build_mercury_surface.py`, `build_venus_surface.py`, `build_titan_surface.py`, `build_enceladus_surface.py`, `build_dawn_surfaces.py`, `build_pluto_charon_surfaces.py`, `build_67p_regions.py`로 다시 만듭니다. 각 스크립트의 대상과 출처는 위의 관측 자료 설명과 [PROJECT_STRUCTURE.md](PROJECT_STRUCTURE.md)에 있습니다.

대용량 자산은 Git LFS로 관리합니다. 저장소를 처음 받은 뒤 `git lfs pull`로 실제 파일을 내려받습니다.

## 테스트

```powershell
python -m unittest discover -s tests
```

`pytest`가 설치되어 있으면 `PYTHONPATH=src python -m pytest tests`로도 실행할 수 있습니다. 일부 테스트는 `assets`의 궤도력 커널과 형상 파일이 필요합니다.
