# Universe 프로젝트 구조

## 한눈에 보기

Python과 Ursina/Panda3D로 만든 3D 우주 관측 시뮬레이터입니다. 실제 크기와 거리 비율로 만든 태양계 지도에서 시작해, 우리은하 지도, 가까운 은하, 외계 행성계, 성운 3D 모델까지 이어서 둘러볼 수 있습니다. 천체 위치는 JPL SPICE 궤도력 커널로 계산하고, 표면과 지형은 NASA·ESA·JAXA 탐사선 관측 자료로 만듭니다.

## 실행 흐름

1. `run.py`(또는 `Universe.exe` 런처)가 `src`를 import 경로에 넣고 `universe.main.run()`을 호출합니다.
2. `main.run()`이 Ursina 창을 만들고 `SolarSystemScene`을 생성합니다. 이 단계에서 다음을 준비합니다.
   - 텍스처: 병렬로 디코딩해 둔 뒤 등록합니다.
   - 천체 메시: 관측 지형과 형상 모델을 불러옵니다.
   - 궤도선과 UI를 만듭니다.
   - 우리은하 장면(`GalaxyView`)을 미리 만들어 둡니다.
3. 매 프레임 `SolarSystemScene.update()`가 다음을 갱신합니다.
   - 현재 시각의 천체 위치(`ephemeris.py`, `orbits.py`)
   - 자전과 조명
   - 카메라
   - 화면 정보
4. 우리은하로 넘어가면 `galaxy.py`가 화면을 맡습니다. 가까운 은하, 외계 행성계, 궁수자리 A* 주위 S성단은 `spatial_scenes.py`가, 성운 볼륨은 `volumes.py`가 맡습니다.
5. 모든 화면은 `performance.py`의 `ScenePipeline`을 거쳐 그립니다. 장면을 별도 버퍼에 렌더링한 뒤 FXAA로 가장자리를 다듬고, 프레임 시간에 맞춰 렌더링 해상도를 조절합니다.

## 루트 파일

| 파일 | 설명 |
| --- | --- |
| `run.py` | 설치 없이 소스에서 바로 실행하는 진입 스크립트입니다. |
| `Universe.exe` | `scripts/UniverseLauncher.cs`로 빌드한 Windows 런처입니다. 시스템 Python으로 `run.py`를 실행합니다. |
| `pyproject.toml` | 패키지 메타데이터입니다. `universe-sim` 실행 명령도 여기서 정의합니다. |
| `requirements.txt` | 실행에 필요한 패키지 목록입니다(numpy, pillow, panda3d, panda3d-gltf, ursina, spiceypy). |
| `README.md` | 기능 소개, 설치 방법, 조작법을 담은 안내 문서입니다. |
| `PROJECT_STRUCTURE.md` | 지금 보고 있는 구조 문서입니다. |
| `.gitattributes` | 대용량 자산(`.bam`, `.glb`, `.bds`, `.bsp`, `.tif` 등)을 Git LFS로 관리하도록 지정합니다. |
| `.gitignore` | 캐시, 빌드 산출물, 검증용 스크린샷(`*-verification.png`)을 Git에서 제외합니다. |
| `.vscode/settings.json` | VS Code의 Python 환경 설정입니다. |

## `src/universe` — 시뮬레이터 패키지

| 파일 | 설명 |
| --- | --- |
| `main.py` | 앱의 중심입니다. `SolarSystemScene` 하나가 텍스처 로딩, 천체·위성·소천체 생성, 셰이더, 카메라 모드(궤도·근접 관측·자유 비행), 입력, UI, 탐사선 비행을 모두 맡습니다. 이 파일 끝의 `run()`이 앱을 시작합니다. 줄 수가 가장 많습니다. |
| `solar_data.py` | 천체 정의 데이터입니다. 행성·위성·소행성·혜성의 반지름, 궤도 요소, 고리, 색을 `BodySpec`, `MoonSpec`, `OrbitalElements`, `SimpleOrbit`, `RingSpec` 형태로 담습니다. |
| `orbits.py` | Julian day 계산, 케플러 방정식 풀이, 궤도 요소로 위치와 궤도선 계산을 맡습니다. 궤도면 회전은 `rotate_orbital_plane` 하나로 모든 계산이 함께 씁니다. |
| `ephemeris.py` | 로컬 JPL SPICE 커널로 태양 중심 위치와 천체 자세(회전)를 계산합니다. 커널이 다루는 기간 밖에서는 근사 궤도로 넘어갑니다. |
| `surfaces.py` | 천체 형상을 다룹니다: 기준 타원체, 관측 반지름 격자로 만드는 구면 지형, OBJ·DSK 형상 모델 읽기, 지표면 충돌과 직사광선 판정. |
| `terrain_shadow.py` | 관측 지형 그림자를 위해 태양 방향에서 깊이를 렌더링합니다. |
| `atmospheres.py` | 행성 구름 꼭대기의 바람 분포를 근사해 대기를 움직입니다. |
| `light.py` | 별빛을 화면에 그리는 방식(점확산 함수)과 밝기 샘플을 계산합니다. |
| `flight.py` | 뉴턴 중력으로 무질량 탐사선의 비행 궤적을 계산합니다. |
| `camera_motion.py` | 화면에 보이는 축을 기준으로 카메라를 회전하고 이동합니다. |
| `solar_sky.py` | 태양계 모든 카메라 모드에서 함께 쓰는 관측 기반 별하늘 배경입니다. |
| `galaxy.py` | 공개 카탈로그로 만든 우리은하 3D 지도입니다(`GalaxyView`). 별, 성운, 외계 행성 호스트를 탐색하고, 태양계와 은하 축척 사이를 오가는 전환도 맡습니다. |
| `galaxy_geometry.py` | 은하 구조(나선팔, 원반 등)의 점 밀도를 절차적으로 생성합니다. |
| `galaxy_volume.py` | 개별 별로 보이지 않는 은하 빛을 연속적인 3D 광도장으로 표현합니다. |
| `stellar_motion.py` | Gaia EDR3 근접 별 카탈로그의 공간 운동으로 시간에 따른 별 위치를 계산합니다. |
| `spatial_scenes.py` | 가까운 은하의 좌표와, 들어가서 관측할 수 있는 외계 행성계와 S성단 3D 장면을 다룹니다. 재생 중 매 프레임 바뀌는 값(복사량, 별까지 거리, 궤도 속도)은 별도 줄에 두어 나머지 HUD 글자를 다시 만들지 않습니다. |
| `galactic_center.py` | 궁수자리 A* 주위 S성단입니다. 발표된 궤도 요소로 케플러 궤도를 계산하고, 블랙홀 질량으로 그림자 반지름을, 같은 거리에서 EHT 고리의 실제 크기를 구합니다. |
| `performance.py` | 렌더링 파이프라인(`ScenePipeline`: 오프스크린 버퍼, FXAA, 동적 해상도, 프레임 속도 제한)과 화면 밖·지평선 너머 지형 패치를 숨기는 `HorizonCuller` 등 프레임 최적화를 맡습니다. 궤도선 셰이더에 창 크기와 렌더링 배율도 전달합니다. |
| `lines.py` | 계단 없는 궤도선 셰이더입니다. 지오메트리 셰이더가 선분을 화면 공간의 띠로 넓히고, 프래그먼트 셰이더가 가장자리를 한 픽셀에 걸쳐 흐리게 합니다. `smooth_line()`으로 선 엔티티에 적용합니다. |
| `volumes.py` | 공개 성운 관측 자료로 만든 구조 모델을 레이 마칭(ray marching)으로 렌더링합니다. |
| `__init__.py` | 패키지 초기화 파일입니다. |

## `scripts` — 자산 준비 스크립트

앱 실행에는 필요하지 않습니다. `assets`의 자료를 처음부터 다시 받거나 다시 만들 때 사용합니다.

| 종류 | 파일 | 설명 |
| --- | --- | --- |
| 내려받기 | `fetch_ephemeris.py` | JPL SPICE 커널(행성·위성·탐사선 궤도, 자세 커널)을 받습니다. |
| | `fetch_textures.py` | 행성 텍스처를 받거나, 원본 영상을 재투영해 텍스처를 만듭니다. 태양·구름·야간광 텍스처도 만듭니다. |
| | `fetch_nasa_surfaces.py` | 관측 표면에 쓰는 NASA 원본 자료(지도, DSK, 형상 OBJ)를 받습니다. |
| | `fetch_asteroid_models.py` | NASA Eyes의 소행성 glTF 모델을 받습니다. |
| | `fetch_galaxy.py` | 공개 카탈로그를 모아 우리은하 지도 데이터를 만듭니다. |
| | `fetch_star_catalog.py` | Hipparcos에서 V ≤ 7.5인 밝은 별을 받습니다. |
| | `fetch_hipparcos_crossmatch.py` | Gaia DR3와 Hipparcos-2 식별자 대응표를 받습니다. |
| | `fetch_star_motion.py` | 설치된 별 카탈로그에 GCNS 고유운동을 결합합니다. |
| | `fetch_gaia_dr4.py` | Gaia DR4 위치 측정(astrometry) 표본을 받습니다. |
| | `fetch_deep_sky.py` | Cosmicflows-4, Virgo·Fornax 은하단 거리 자료를 받습니다. |
| | `fetch_planet_systems.py` | NASA Exoplanet Archive에서 외계 행성 측정값을 받습니다. |
| | `fetch_solar_hosts.py` | 외계 행성 호스트 별의 등급과 하늘 좌표를 받습니다. |
| | `fetch_solar_sky.py` | NASA SVS의 은하 좌표 별빛 지도를 태양계 배경용으로 준비합니다. |
| | `fetch_nebulae.py` | 허블·웹 망원경의 성운 관측 자료를 받습니다. |
| | `fetch_galactic_center.py` | VizieR에서 S성단 궤도 요소(Gillessen et al. 2017, J/ApJ/837/30)를 받아 `s_stars.json`을 만들고, EHT 공개 영상의 고리 바깥을 어둡게 처리한 텍스처를 만듭니다. |
| | `fetch_pillars.py` | 창조의 기둥 STL을 볼륨 데이터로 변환합니다. |
| 지형 생성 | `build_earth_surface.py` | NOAA ETOPO 2022로 지구 고도 격자를 만듭니다. |
| | `build_mercury_surface.py` | MESSENGER 고도 자료로 수성 지형을 만듭니다. |
| | `build_venus_surface.py` | Magellan 고도계 자료로 금성 지형을 만듭니다. |
| | `build_titan_surface.py` | Cassini GTDR 고도 자료로 타이탄 지형을 만듭니다. |
| | `build_enceladus_surface.py` | Cassini 반지름 격자와 지도로 엔셀라두스 지형을 만듭니다. |
| | `build_dawn_surfaces.py` | Dawn 형상 커널과 지도로 세레스·베스타 지형을 만듭니다. |
| | `build_pluto_charon_surfaces.py` | USGS New Horizons 고도 모델로 명왕성·카론 지형을 만듭니다. |
| | `build_67p_regions.py` | 67P 혜성의 SHAP7 지역 구분을 Rosetta DSK 메시에 맞춥니다. |
| | `build_pds_plate_mesh.py` | PDS OBJ 형상을 Panda3D 메시로 변환합니다. |
| 볼륨 변환 | `voxelize_cassiopeia.py` | Chandra의 카시오페이아 A 자료를 발광 볼륨으로 변환합니다. |
| | `voxelize_homunculus.py` | 호문쿨루스 성운과 SN 1006 STL을 표시용 볼륨으로 변환합니다. |
| 런처 | `UniverseLauncher.cs`, `build_launcher.ps1` | `Universe.exe` 런처의 C# 소스와 빌드 스크립트입니다. .NET Framework 4 `csc.exe`로 빌드합니다. |

## `assets` — 실행에 쓰는 자료

대부분 Git LFS로 관리합니다. 처음 받을 때 `git lfs pull`이 필요합니다.

| 폴더 | 내용 |
| --- | --- |
| `assets/textures` | 행성·위성·소천체 표면 지도(jpg/png, 약 130개)입니다. 파일 이름(stem)이 텍스처 키로 쓰입니다. 예를 들어 `mars_viking`은 `mars`보다 먼저 선택됩니다. |
| `assets/textures/nebulae` | 성운 관측 영상(허블·웹·찬드라 등, 약 160개)입니다. |
| `assets/models/asteroids` | 소행성 형상 모델입니다: NASA Eyes glTF, PDS 형상 OBJ, 미리 변환한 `.bam`. `eyes_asteroid_models.json`에 모델 회전과 크기 정보가 있습니다. |
| `assets/models/moons` | 작은 위성 형상 모델(포보스, 데이모스, 토성 소위성 등)입니다. |
| `assets/models/comets` | 혜성 형상 모델입니다(67P, 하틀리 2, 템펠 1, 빌트 2). |
| `assets/models/ceres` | 세레스 glTF 모델입니다. |
| `assets/models/nebulae` | 성운·초신성 잔해 3D 모델입니다(카시오페이아 A, 게 성운 등). |
| `assets/science` | 과학 원자료와 변환 결과입니다: DSK 형상 커널(`.bds`), 고도·반지름 격자(`.npz`, `.npy`, `.tif`), 별·은하 카탈로그(`.npz`, `.tsv`), S성단 궤도 요소(`s_stars.json`), 성운 볼륨. |
| `assets/science/ephemeris` | SPICE 커널입니다(`.bsp` 궤도, `.bc` 자세, `.tpc` 상수, `.tls` 윤초). |
| `assets/science/akatsuki` | 금성 구름 관측 자료입니다(Akatsuki UVI, netCDF). |
| `assets/science/opal` | 목성 관측 지도입니다(허블 OPAL). |
| `assets/science/viking` | 화성 표면 지도 타일입니다(Viking). |

## `tests` — 자동 테스트

다음 명령으로 실행합니다.

```bash
PYTHONPATH=src python -m pytest tests
```

일부 테스트는 `assets`의 커널과 형상 파일이 있어야 합니다.

| 파일 | 검증 내용 |
| --- | --- |
| `test_orbits.py` | Julian day, 케플러 방정식 풀이, 행성과 소행성 위치, 지리 좌표의 낮과 밤 판정 |
| `test_ephemeris.py` | SPICE 위치가 천체 중심을 가리키는지, 커널 기간 경계에서 출처가 바뀌는지, 회전 커널을 어떤 기간에 쓰는지 |
| `test_surfaces.py` | 관측 지형 격자의 기준과 해상도, 형상 메시 |
| `test_flight.py` | 탐사선이 회전한 실제 지형과 충돌하고 접촉하는지 |
| `test_atmospheres.py` | 대기 바람 방향과 주기, 화성 계절 계산 |
| `test_camera_motion.py` | 카메라 회전, 목표 접근, 축척 전환 중 카메라 자세 유지 |
| `test_inspect_visibility.py` | 관측 모드별 천체·궤도·라벨 표시와 마우스 선택 |
| `test_galaxy.py` | 은하 카탈로그 검색, 외계 행성 선택, 궤도선 샘플링, HUD 수치의 유효숫자 표시 |
| `test_nebulae.py` | 성운 모델 열기, 전환, 미리보기 카메라 복원 |
