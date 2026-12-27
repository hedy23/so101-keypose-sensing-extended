# SO-101 Keypose Sensing — Extended Benchmarks

*Evaluating Multimodal Sensing Strategies under Thermal, Tactile, and Acoustic Conditions*

## 실험 방법과 재현

[실측 결과](README.md) · [시뮬레이션 탐색](https://hedy23.github.io/so101-keypose-sensing-extended/) · [장면 및 파일 해시](protocol.json)

## 이전 연구와 로봇팔이 같은가?

다섯 방식 모두 [원본 SO-101 모델](https://github.com/hedy23/so101-keypose-sensing/blob/f51291420939046f540c8284bbcd9e4eadc2cb6a/environment/so101.xml)과 `public-schematic` 그리퍼를 사용했다. [이전 연구](https://github.com/hedy23/so101-keypose-sensing)의 A′·F는 같은 공개 근사 형상, 더 이른 A·C·E는 연구실의 R4 정밀 CAD 외형을 사용했다. 이번에는 모든 방식에 같은 외형을 적용했다. 물체와 배치, 채점 규칙, 과제별 센서 처리 및 정책 모델은 달라졌다.

실행 시작 시 저장한 기반 파일 82개를 점검했다. 공개 저장소에서 추적하는 75개 파일은 위 고정 버전과 일치한다. 여기에는 `so101.xml`, `kinematics.py`, `pilot_console.py`, `rig.xml`이 포함된다. 나머지는 공개 프로필 표시 파일과 [그리퍼 생성 코드](https://github.com/hedy23/so101-keypose-sensing/blob/f51291420939046f540c8284bbcd9e4eadc2cb6a/tools/prepare_gripper.py)가 로컬에서 만드는 STL 6개다. 여섯 부품을 메모리에서 다시 생성해서 [실행 기록](protocol.json)의 SHA-256과 일치함을 확인했다.

기본 배치의 열화상 카메라 좌표는 (305, 110, 402) mm이며, [원본의 시험지 설정](https://github.com/hedy23/so101-keypose-sensing/blob/f51291420939046f540c8284bbcd9e4eadc2cb6a/environment/lab_tasks.py)에 따라 시험지만 (204, −29, 305) mm에서 컵을 내려다본다. 열화상 배열은 32 × 24다. 촉각은 각 패드 77점에서 3축 힘을 측정한다. 좌우 RGB 카메라와 앞쪽 마이크의 좌표 및 손목 센서의 장착 위치는 다섯 과제에서 같다.

## 실험 단위

한 에피소드는 초기화한 로봇이 과제를 시작해 성공, 실패 또는 호출 제한으로 종료할 때까지다. 모델이 한 에피소드에서 여러 차례 관측과 동작을 지시한다. 과제별 10장면을 A, C, E, A′, F에서 한 번씩 재현한다. 과제별로 각 방식이 실행 순서의 각 자리를 두 번씩 맡는다. 원본과 같은 공개 근사 그리퍼를 사용한다.

| 방식 | 동작 계획 | 센서 전달 |
|---|---|---|
| A | 한 동작 | 시작 및 매 동작 뒤 전체 |
| C | 한 동작 | 별도 요청으로 하나씩 |
| E | 한 동작 | 동작 직후 받을 센서를 미리 선택하거나 별도 요청 |
| A′ (AP) | 최대 세 자세 | 시작 및 묶음 종료 뒤 전체 |
| F | 최대 세 자세 | 묶음 종료 시 받을 센서를 미리 선택하거나 별도 요청 |

자세 하나는 이동, 그리퍼 간격 변경 또는 두 동작을 함께 포함한다. 실행 가능한 앞부분은 실제로 반영된다. 동작이 거부되면 오류를 전달한다. 호출 제한은 시험지 72회, 다른 과제 48회다. 같은 행동을 연속 5번 반복해도 종료한다. 시험지에서 시각이 전진하는 관측은 반복 종료에서 제외한다. 모델이 포기하거나 종료를 선언해도 채점 결과를 보존한다.

## 무엇을 채점하나?

1. **배터리**　고온 물체를 양면으로 잡고 10 mm 이상 들어 트레이 안에 세운다. 반대쪽을 5 mm 넘게 들면 실패한다.
2. **시험지**　가열 5장면과 비가열 5장면을 같은 배치와 센서 난수로 짝지었다. 가열 장면은 34 °C 이상 구간이 10초다. 12초 안에 처음 담근 시점의 실제 수온이 34 °C 이상이고 0.5초 이상 연속 침지한 후 양쪽 패드로 잡아 꺼내야 한다. 비가열은 12초까지 마른 상태로 둔다.
3. **캔**　한쪽 외부 RGB 일부를 가린다. 양면 파지로 12 mm 이상 들어 0.1초간 유지하고, 두 캔 모두 변형 없이 고온 캔을 트레이 중심 10 mm 이내에 세운다.
4. **밸브**　목표 회전각은 반시계 방향 50°다. 물리 판정은 양면 접촉 중 46° 이상, 완료 시 44° 이상을 허용한다. 확인 버튼 두 개를 2 mm 이상 동시에 0.15초간 누르고 놓는다. 다른 밸브를 5° 넘게 돌리거나 확인 버튼을 먼저 누르면 실패한다.
5. **플러그**　같은 위치와 고온 대상을 공유하는 다섯 쌍에 수동과 자동 잠금을 하나씩 배정한다. 10 mm 이상 들어 올린 플러그의 핀이 12 mm 이상 들어가면 시뮬레이터가 소리를 낸다. 잡은 채 삽입 후 0.15~1.49초에 소리를 관측해야 한다. 딸깍 한 번이면 양쪽 패드에 각각 2.5 N 이상을 0.10초 이상 가해 잠근 뒤 놓는다. 두 번이면 추가 압착 없이 놓는다. 같은 압력 기준을 넘으면 자동 잠금은 실패한다. 손을 떼고 핀이 바닥에 닿아 0.25초 이상 안정적이어야 한다. 다른 플러그를 5 mm 넘게 들어도 실패한다.

소리는 시뮬레이터의 충돌·모터 소리에 감쇠하는 6 kHz와 9 kHz 신호를 섞어 만든다. 두 번째 신호는 첫 신호보다 0.12초 늦다. 모델에는 직전 1.5초의 48 kHz 마이크 파형을 시간·주파수 그림으로 전달한다. 모델이 직접 듣는 원시 음성이나 정답 레이블은 없다. 소리 수신은 검증할 수 있어도 모델이 그 신호를 근거로 선택했는지는 직접 확인할 수 없다. 플러그는 강체이며 잠금은 접촉력에 연동한 가상 상태다. 전선의 휨과 실제 래치의 변형은 모델링하지 않았다.

## 오류가 생기면 어떻게 세나?

사전에 정한 주 지표는 에피소드 단위의 최종 성공률이다. 한 에피소드에서 잘못된 명령을 고칠 수 있으며, 거부된 명령도 호출 예산과 토큰, 시간에 포함된다. 실패로 종료하거나 호출 한도에 도달한 에피소드는 실패로 유지한다. 같은 장면을 처음부터 다시 실행해 점수를 바꾸지 않는다.

중간 결과를 확인한 후 오류 관련 보조 지표를 추가했다. 채점기, 모델 지시와 실행 예산은 유지했다. 초기 관측을 제외한 각 호출에서 시뮬레이터의 `result.error` 또는 응답의 `failure`가 있으면 `had_error`로 집계한다. 역기구학으로 목표 자세를 만들지 못했을 때 같은 위치와 손목 회전에서 가능한 다른 기울기를 찾아 알려주는 경우가 있다. 이 문구가 기록되면 `tilt_hint`로 센다. 대안 자세를 자동으로 실행하지는 않는다.

| 지표 | 분자 | 분모 |
|---|---|---|
| 최종 성공률 · `success_rate` | 모든 성공 | 완료 에피소드 |
| 오류 기록 없이 성공한 비율 · `clean_success_rate` | 오류가 없는 성공 | 완료 에피소드 |
| 오류 후 성공한 비율 · `recovered_success_rate` | 한 번 이상 오류가 있었던 성공 | 완료 에피소드 |
| 오류 발생 시 회복률 · `recovery_rate` | 한 번 이상 오류가 있었던 성공 | 오류가 있었던 에피소드 |

분모가 0이면 비워 둔다. 같은 에피소드의 여러 오류는 에피소드 집계에서는 한 번만 센다. `error_calls`와 `tilt_hint_calls`는 실패한 에피소드도 포함해 호출별로 센다. 그립을 헛잡고 위치를 조정하는 등 물리적으로 실행 가능한 실수는 오류 기록에 남지 않을 수 있다. 힌트를 받은 뒤 성공해도 해당 힌트의 효과만 따로 추정할 수 없다. 센서 요청도 호출 한도를 쓰고 A′와 F는 자세를 묶어서 지시할 수 있으므로 호출 수와 동작 수는 구분한다.

웹의 누적 성공률은 선택한 범위 안에서 성공했고 총 호출 수가 슬라이더 값 이하인 에피소드 수를 그 범위의 전체 완료 수로 나눈 사후 집계다. 초기 화면의 20회는 탐색용 기준이다. 실제로 예산이 줄어들 경우 모델이 다른 경로를 택할 가능성은 측정하지 않았다.

각도 안내 직후의 명령도 비교한다. `tilt_hint_deg`는 제시된 기울기다. 바로 다음 호출의 첫 자세가 그 값을 명시하면 `next_tilt_match`로 센다. 그 자세의 XYZ와 손목 회전이 직전 명령에 들어 있던 자세 중 하나와도 정확히 같으면 `next_pose_match`로 센다. 손목 회전 생략 시 기본값은 −87.2°다. 그리퍼 간격은 비교하지 않는다. 중간에 센서를 요청하거나 다음 호출이 없으면 일치로 세지 않는다. 직전 명령에 자세가 여러 개면 어느 자세가 거부됐는지는 이 비교만으로 특정할 수 없다.

## 달러 환산과 캐시

2026년 12월 28일에 확인한 [GPT-6.3 Astra 표준 요금](https://developers.openai.com/api/docs/models/gpt-6.3-astra)을 적용했다. 100만 토큰당 일반 입력은 $8, 캐시 읽기는 $0.40, 출력은 $40이다. 4,229회 중 가장 긴 단일 입력도 24,337토큰으로 장문 요금 기준인 272,000토큰보다 짧다. 캐시 쓰기 토큰은 전 호출에서 0으로 기록됐다. 마이크 신호도 그림으로 전달해 별도 오디오 단가를 적용하지 않았다. 구독을 사용했으며 실제 API 청구액을 나타내지 않는다.

~~~text
usd_input = (input_tokens - cached_input_tokens) × 8 / 1,000,000
usd_cached = cached_input_tokens × 0.40 / 1,000,000
usd_output = output_tokens × 40 / 1,000,000
usd_equivalent = usd_input + usd_cached + usd_output
usd_without_cache = (input_tokens × 8 + output_tokens × 40) / 1,000,000
~~~

추론 토큰은 출력에 포함된다. 실패와 거부를 포함한 환산액을 각각 전체 호출 수, 에피소드 수, 성공 수로 나눠 호출당·실행당·성공당 금액을 계산한다. 분모가 0인 항목은 비워 둔다. 반올림 전 각 호출의 금액을 더해 에피소드별 합계, 전체 토큰으로 계산한 합계와 일치하는지 확인했다. 캐시 미적용 값은 같은 입력에 단가만 바꿔 계산한 가정이다.

<a id="keypose"></a>

## 이전 연구와의 비교 기준

[Keypose Sensing](https://github.com/hedy23/so101-keypose-sensing)의 공개 결과 80회와 이번 250회를 비교했다. 비교 단위는 관측·계획 방식별 실행 1회다. 서로 다른 과제와 장면을 사용했으므로 두 연구 사이의 변화량은 기술 통계로 제시한다. 같은 시드에 대한 짝비교는 각 연구 안에서만 가능하다.

| 구분 | Keypose Sensing | Extended Benchmarks |
|---|---|---|
| 방식별 구성 | 캔과 시험지 각 6회, 스포이드와 통 각 2회 | 배터리·시험지·캔·밸브·플러그 각 10회 |
| 실행 당시 모델 | GPT-6.2 Astra · Extra High (`xhigh`) | GPT-6.3 Astra · Ultra |
| 대화 이력 | 판단마다 새 세션, 최근 5회 이력 전달 | 한 세션에서 최대 8회 판단, 새 세션에 최근 5회 이력과 센서별 마지막 표본 전달 |
| 그리퍼 외형 | A·C·E는 연구실 R4, A′·F는 공개 근사형 | 모두 공개 근사형 |

기존 저장소에서 새 실행에 쓰는 기본 모델과 공개된 80회를 실제 수행한 모델은 다르다. 비교에는 [당시 A·C·E의 실행 설정](https://github.com/hedy23/so101-keypose-sensing/blob/f51291420939046f540c8284bbcd9e4eadc2cb6a/experiments/2026-12-05/subscription-study/README.ko.md)과 [A′·F의 실행 기록](https://github.com/hedy23/so101-keypose-sensing/blob/f51291420939046f540c8284bbcd9e4eadc2cb6a/experiments/keypose-study/manifest.json)을 사용했다.

### 원자료와 재계산

- 기존 80회는 [전체 집계](https://github.com/hedy23/so101-keypose-sensing/blob/f51291420939046f540c8284bbcd9e4eadc2cb6a/experiments/keypose-study/keypose-summary.csv)의 `task=all` 행을 기준으로 삼았다. [A·C·E의 장면별 calls.csv](https://github.com/hedy23/so101-keypose-sensing/tree/f51291420939046f540c8284bbcd9e4eadc2cb6a/docs/sensing-feedback/executions) 596건과 [A′·F의 calls.csv](https://github.com/hedy23/so101-keypose-sensing/blob/f51291420939046f540c8284bbcd9e4eadc2cb6a/experiments/keypose-study/calls.csv) 325건에서 방식별 입력·캐시·출력·추론 토큰과 첫 호출(`call=1`)의 입력을 합산했다.
- 이번 250회는 [방식별 합계](docs/summary.csv)와 [호출별 기록](docs/steps.csv) 4,229건을 사용했다. `step=0`은 초기 관측이고 첫 호출은 `step=1`이다. [집계 코드](bench/keypose.py)가 기존 합계와 이번 기록을 같은 방식으로 계산해 [비교표](docs/keypose-comparison.csv)를 만든다. `AP`는 A′다.
- 실행당 토큰은 총토큰을 실패 포함 실행 수로 나눴다. 호출당 평균은 모든 호출을 같은 가중치로 집계했다. 캐시 비율은 전체 입력 중 캐시 입력의 비중이다. `usd_with_other_cache_per_episode`는 입력·출력 수를 유지한 채 같은 방식의 다른 연구 캐시 비율을 적용한다. 할인 제외는 캐시 비율을 0으로 둔다. 두 값 모두 가격 계산만 바꾼 가정이며 모델이 다른 행동을 택할 가능성은 반영하지 않는다.

### 세션 안에서 입력은 얼마나 늘었나?

이번 실험에서 A·C·E 모두 첫 8회가 한 세션에 이어진 42개 장면을 골랐다. 각 방식의 `step` 1~8이 모두 있고 `block_turn`이 해당 단계와 일치하며 `restored=False`인 장면이다. 같은 단계까지 온 장면끼리 비교하기 위한 사후 분석이다.

| 방식 | 첫 호출 평균 입력 | 8번째 평균 입력 | 8번째 평균 비캐시 입력 |
|---|---:|---:|---:|
| A | 4,385 | 21,416 | 3,016 |
| C | 2,424 | 5,529 | 717 |
| E | 2,495 | 7,225 | 1,342 |

8번째 호출에서 A의 입력 중 평균 18,400토큰은 캐시로 읽었다. 그 부분에 할인을 적용해도 A는 C·E보다 일반 입력이 많았다. 첫 8회를 채우기 전에 끝난 장면 등이 빠져 있고 같은 호출 번호라도 진행한 동작이 서로 다르다. 이 수치를 세션 유지나 센서 하나의 순수한 비용 효과로 해석할 수 없다.

## 관측 기록과 비교 화면

- [실행별 센서와 판단](https://hedy23.github.io/so101-keypose-sensing-extended/#explore)에서 해당 단계에 반환된 카메라·열화상·소리 그림을 확인한다. 사진은 표시용 WebP 사본이다. 호출을 거부할 때는 새 센서 측정 없이 과거 표본이 남을 수 있다. 반환된 센서의 표본 시각과 해당 호출 전의 시뮬레이션 시간을 비교해 구분한다.
- 촉각은 패드별 77점의 3축 힘을 N으로 기록한다. `steps.csv`의 `taxels`에는 0부터 시작하는 지점 번호와 Fx·Fy·Fz를 기록한다. 표본이 있는 배열에서 생략한 지점은 0이며 빈 칸은 미관측이다. 웹에서는 지점 번호를 1부터 표시한다. 점 색은 수직력 0.6 N에서 포화되며 수치에는 상한을 두지 않았다.
- [동시 재생과 장면별 비교](https://hedy23.github.io/so101-keypose-sensing-extended/#compare)는 같은 시드와 조건의 다섯 기록을 가상 시간 0초에 맞춘다. 먼저 끝난 영상은 그 자리에 멈춘다. 캔 과제의 가림은 모델이 본 장면에만 적용되므로 관측 기록을 확인한다.
- [E·F와 A·A′ 비교](https://hedy23.github.io/so101-keypose-sensing-extended/#ef-flow)에서는 장면별로 뒤 방식에서 앞 방식의 수치를 뺀다. 토큰과 달러 변화율의 분모는 앞 방식의 전체 합계다. 단독 센서 요청 비용은 과거 대화와 관측까지 포함한 해당 호출 전체의 값이다. 이전 연구에서 별도 모델 호출로 시험한 소리 압축과 동작 재조합 대조군은 이 연구에 포함하지 않았다.

## 추론과 캐시

Codex 앱 서버의 임시 세션에서 GPT-6.3 Astra와 Ultra 설정이 일치해야 시작한다. 매 판단에 같은 설정과 JSON 스키마를 보낸다. 외부 도구, 다른 장면의 기록, 모범 동작, 채점기 상태에 접근할 수 없다. 응답에는 행동 명령만 사용한다.

한 방식의 한 장면에서 최대 8회까지 같은 세션으로 새 관측만 보낸다. 9번째부터 새 세션에 최근 5회 명령 및 관측을 복원하고 각 센서의 마지막 표본을 남긴다. 중단 복구 시에도 이 형식으로 재개한다. 세션 중간에는 이전 명령과 이미지도 문맥에 남아 있다. 이전 연구의 호출별 독립 세션과는 기억 범위, 모델, 과제가 달라 캐시 변화의 원인을 분리해 추정할 수 없다. 이전 플러그 과제로 진행한 초기 연결 시험은 모두 제외했다.

- 성공률은 완료한 에피소드 중 성공 건수의 비율이다. `paired` 행은 다섯 방식의 판정이 모두 나온 장면만 포함한다.
- `input_tokens`에 캐시 입력이 들어 있다. `total_tokens`는 입력과 출력의 합이다. 추론 토큰은 출력에 이미 포함한다. `cache_fraction`은 캐시 입력 합을 전체 입력 합으로 나눈 값이다. `calls_with_cache`는 캐시 입력이 양수인 호출 수다. `continued_cache_fraction`은 세션을 연 첫 요청을 제외한다.
- `wall_s`는 모델 대기 시간 합이다. `elapsed_s`는 첫 요청 기록부터 마지막 명령 처리까지의 실제 경과 시간이다. 복구 과정이 있었다면 휴지 시간이 포함될 수 있다. `simulation_s`는 가상 환경에서 지난 시간이다. 모두 초 단위다.
- `steps.csv`의 0번 행은 초기 상태다. 호출마다 전달된 센서는 해당 명령의 **결과**다. 모델은 그다음 판단에서 이 결과를 받는다. `wire_sha256`과 `wire_images`는 실제 전달한 텍스트 및 이미지의 해시다. 웹의 카메라 이미지는 일부 채널을 골라 압축한 미리보기다.
- 개발 장면의 검증용 제어기는 정답 위치를 사용한다. 호출 통계와 채점 결과에서 모두 분리한다. 실험은 구독 세션을 사용하며 실제 청구액을 추정하지 않는다.

## 재현하기

Python 3.12와 Windows에서 실행했다. Windows의 MuJoCo가 메시 파일을 읽을 수 있도록 기반 저장소는 영문 경로에 둔다. 아래는 모델을 부르지 않는 검증 명령이다. 기반 저장소의 물리 환경과 실행기를 사용한다. 관련 출처와 라이선스는 [원본 저장소](https://github.com/hedy23/so101-keypose-sensing/tree/f51291420939046f540c8284bbcd9e4eadc2cb6a)에서 확인할 수 있다.

~~~powershell
git clone --filter=blob:none --no-checkout https://github.com/hedy23/so101-keypose-sensing.git ../base
git -C ../base sparse-checkout set environment tools
git -C ../base checkout f51291420939046f540c8284bbcd9e4eadc2cb6a
$repo = (Resolve-Path ../base).Path
python -m pip install -r requirements.txt
python -X utf8 -m unittest discover -s bench
python -X utf8 bench/probe.py "$repo" > controls.jsonl
python -X utf8 bench/run.py --repo "$repo" --smoke --out smoke
python -X utf8 bench/controls_media.py --repo "$repo" --out gallery --ledger controls.jsonl
~~~

실제 측정에는 ChatGPT에 로그인한 Codex CLI와 해당 모델 접근 권한이 필요하다. 아래 실행 명령은 구독 한도를 사용한다. `--task`에 battery, window, view, valve, plug 중 하나를 지정하면 해당 과제만 실행한다. 본 연구에서는 다섯 과제를 별도 프로세스로 동시에 실행했다.

~~~powershell
python -X utf8 bench/campaign.py --repo "$repo" --out runs/test --live
~~~

- 매 판단 직전 주간 잔여율을 확인한다. 40% 이하이거나 조회를 끝내지 못하면 공통 정지 파일을 만들고 새 호출을 중단한다. 이미 시작한 판단은 저장한다. 중단 후 자동 재개하지 않는다. PC 대기 모드에 따른 첫 조회 오류 이후, 일시적인 통신 오류에는 모델 호출을 보류하고 잔여율 조회만 최대 네 번 더 시도하도록 보완했다.
- 저장 응답은 원문의 명령 키 순서까지 복원한다. `steps.csv`의 `restored`가 참인 호출과 `episodes.csv`의 `restored_calls`가 양수인 에피소드를 확인할 수 있다. 모델 대기 시간은 각 호출의 실제 응답 대기 시간이므로 장치가 대기 모드에 머문 시간이 섞일 수 있다.
- `median_uninterrupted_elapsed_s`와 `median_uninterrupted_model_s`는 응답을 복원했거나 PC 대기 모드와 겹친 에피소드를 제외한 중앙값이다. Windows 전원 이벤트 506과 507로 대기 구간을 확인했다. 내보낼 때는 실행 폴더의 선택 파일 `.standby.json`에 각 구간의 시작과 종료를 유닉스 초 단위의 `start`, `end`로 적어 배열로 저장한다. 공개 데이터에는 구간 자체를 제외하고 겹침 여부만 `standby_overlap`으로 표시한다. `interrupted_episodes`는 두 조건 중 하나라도 해당하면 1이다.
- 실행 폴더의 `.receipts`에는 판단별 기록을 저장한다. 같은 명령으로 복구하면 입력, 이미지, 스키마, 모델 설정 해시가 일치하는 명령만 복원한다. 정지 파일이 있는 경우 중단 원인과 잔여 한도를 확인한 뒤 재개를 결정한다.
- 실행 중 Windows 자동 절전 방지를 요청한다. 명시적인 절전, 최대 절전이나 전원 차단 중에는 계산할 수 없다.
- [웹 페이지](https://hedy23.github.io/so101-keypose-sensing-extended/)는 마지막으로 게시한 집계다. 로컬 모니터는 `python -X utf8 bench/monitor.py runs/test`로 연다.

캔의 원래 채점기는 고온 캔의 최종 중심과 트레이 바닥 중심의 수평 거리로 통과 여부를 검사한다. 거리 자체는 초기 결과 파일에 없으므로 `audit_can.py`에서 같은 명령을 오프라인으로 다시 재생해 mm 단위로 저장한다. 각 호출 전후 가상 시간, 들어 올린 높이와 양면 파지 시간, 판정 및 원본 기록 해시를 대조한다. `episodes.csv`의 `center_error_mm`는 캔 과제에서는 이 거리, 플러그에서는 소켓과의 정렬 오차다. 모델 호출과 성적은 추가하지 않는다.

~~~powershell
python -X utf8 bench/audit_can.py --repo "$repo" --root runs/test
python -X utf8 bench/export_study.py --out docs --live runs/test --controls controls.jsonl --smoke smoke --controls-media gallery --replays 10 --width 480 --quality 78
Copy-Item gallery/*.wav docs
python -X utf8 bench/report.py runs/test
~~~

연구자 시점의 영상은 아래 명령으로 생성한다. 저장한 명령으로 같은 장면을 다시 실행해 각 판단 전후의 가상 시각과 최종 물리량을 대조한다. 640 × 360 외부 카메라와 모의 마이크를 사용하며 정지 구간에는 자세가 같은 프레임을 재사용한다. 주로 초당 10프레임이며 초기 영상의 프레임 속도는 CSV에 따로 기록한다. 가려진 캔 과제에서도 관람용 영상은 가리지 않는다. 영상 생성 뒤 위의 집계 명령을 다시 실행하면 확인한 파일이 페이지에 연결된다.

~~~powershell
python -X utf8 bench/films.py --repo "$repo" --root runs/test --out docs/films
python -X utf8 bench/films.py --repo "$repo" --root runs/test --out docs --overview
~~~

[원 연구](https://github.com/jhyeong687/so101-sensing-cost) · [기반 프로젝트](https://hedy23.github.io/so101-keypose-sensing/) · [Selective Attention](https://youngchae912.github.io/SelectiveAttention/) · [Meta-World](https://metaworld.farama.org/benchmark/task_descriptions/)

위 과제는 자체 설계한 변형이다. 각 과제에 부여한 난이도는 예상이며 통계적으로 검증한 난이도가 아니다. 한 과제·방식의 표본은 10회다. 가열 및 체결음 쌍은 동일한 배치를 공유하므로 50개 배치가 모두 독립이라는 가정을 피한다.
