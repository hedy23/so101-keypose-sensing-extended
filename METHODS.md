# 실험 방법과 재현

[실측 결과](README.md) · [시뮬레이션 탐색](https://hedy23.github.io/so101-thermal-touch/) · [장면 및 파일 해시](protocol.json)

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

- 매 판단 직전 주간 잔여율을 확인한다. 40% 이하이거나 조회가 실패하면 공통 정지 파일을 만들고 새 호출을 중단한다. 이미 시작한 판단은 저장한다. 중단 후 자동 재개하지 않는다.
- 실행 폴더의 `.receipts`에는 판단별 기록을 저장한다. 같은 명령으로 복구하면 입력, 이미지, 스키마, 모델 설정 해시가 일치하는 명령만 복원한다. 정지 파일이 있는 경우 중단 원인과 잔여 한도를 확인한 뒤 재개를 결정한다.
- 실행 중 Windows 자동 절전 방지를 요청한다. 명시적인 절전, 최대 절전이나 전원 차단 중에는 계산할 수 없다.
- [웹 페이지](https://hedy23.github.io/so101-thermal-touch/)는 마지막으로 게시한 집계다. 로컬 모니터는 `python -X utf8 bench/monitor.py runs/test`로 연다.

~~~powershell
python -X utf8 bench/export_study.py --out docs --live runs/test --controls controls.jsonl --smoke smoke --controls-media gallery --replays 10 --width 480 --quality 78
Copy-Item gallery/*.wav docs
python -X utf8 bench/report.py runs/test
~~~

연구자 시점의 영상은 아래 명령으로 생성한다. 저장한 명령으로 같은 장면을 다시 실행해 각 판단 전후의 가상 시각과 최종 물리량을 대조한다. 640 × 360 외부 카메라와 모의 마이크를 사용하며 정지 구간에는 자세가 같은 프레임을 재사용한다. 주로 초당 10프레임이며 초기 영상의 프레임 속도는 CSV에 따로 기록한다. 가려진 캔 과제에서도 관람용 영상은 가리지 않는다. 영상 생성 뒤 위의 집계 명령을 다시 실행하면 확인한 파일이 페이지에 연결된다.

~~~powershell
python -X utf8 bench/films.py --repo "$repo" --root runs/test --out docs/films
~~~

[원 연구](https://github.com/jhyeong687/so101-sensing-cost) · [기반 프로젝트](https://hedy23.github.io/so101-keypose-sensing/) · [Selective Attention](https://youngchae912.github.io/SelectiveAttention/) · [Meta-World](https://metaworld.farama.org/benchmark/task_descriptions/)

위 과제는 자체 설계한 변형이다. 각 과제에 부여한 난이도는 예상이며 통계적으로 검증한 난이도가 아니다. 한 과제·방식의 표본은 10회다. 가열 및 체결음 쌍은 동일한 배치를 공유하므로 50개 배치가 모두 독립이라는 가정을 피한다.
