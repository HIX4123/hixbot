# Hixbot 로드맵

이 문서는 Hixbot을 다음 단계로 끌고 가기 위한 작업 우선순위를 정리한 것입니다.
개발이 몰아서 진행되다 몇 주씩 멈추는 패턴이 있어서, 다시 돌아왔을 때
"뭐부터 하지"를 고민하는 시간을 줄이는 게 이 문서의 목적입니다.

마지막 갱신: 2026-07-29

## 현재 상태 요약

- MVP는 완성되어 있고 핵심 로직(응답 판단, 학습 재개 커서 등)의 테스트는
  탄탄한 편입니다. CI(GitHub Actions)와 게이트/판단/검색 결정 로깅은
  Phase 1에서 추가했지만, Docker 같은 배포용 인프라는 아직 없습니다
  (의도적 보류, Non-goals 참고).
- 아직 상시 실사용 단계는 아니고, 로컬에서 가끔 켜서 테스트하는 수준입니다.
- 목표는 포트폴리오가 아니라 **친구들과 실제로 쓰는 게임/잡담방 봇**으로
  키우는 것입니다.
- 멀티서버 정식 배포나 TypeScript 이관은 현재 계획에 없습니다
  (자세한 이유는 맨 아래 [Non-goals](#non-goals-지금은-보류) 참고).

## 우선순위 원칙

다음으로 하고 싶은 건 **대화 품질 개선**(봇이 더 적절한 타이밍에, 더
자연스럽게 끼어들게 만드는 것)입니다. 다만 Phase 1의 항목들은 "안정화"가
목적이 아니라, 이걸 먼저 해결하지 않으면 Phase 2에서 뭘 튜닝해도 결과를
신뢰할 수 없기 때문에 먼저 처리합니다. 예를 들어 검색 결과에 점수 하한이
없는 상태로는 "왜 봇이 뜬금없는 소리를 하는지" 튜닝을 해도 원인을 특정할
수 없습니다.

## Phase 1 — 품질 튜닝의 전제 조건 ✅ 완료 (2026-07-27)

작은 작업들이라 한 세션에 묶어서 처리 가능합니다.

- [x] **Qdrant 삭제 버그 수정** — `/hix wiki delete`가 SQLite/Markdown에서만
      지우고 Qdrant 포인트는 남겨서, 삭제된 항목이 계속 검색·인용됩니다.
      프라이버시 약속과도 어긋나고, 지운 게 계속 답변에 섞이면 "왜 이상한
      말을 하는지" 진단 자체가 불가능해집니다.
      → `QdrantRetriever.delete_points` 신설(chunk_id → uuid5 결정론적
      point id), `/hix wiki delete`에 연결.
- [x] **검색 결과 점수 하한 + 쿼리 벡터 개선** — 지금은 관련 없는 결과도
      top-5를 그대로 주입하고, 현재 메시지 하나만으로 벡터 검색을 합니다.
      "ㅋㅋ", "ㅇㅇ" 같은 짧은 메시지가 무의미한 검색 결과를 끌어옵니다.
      봇이 뜬금없는 소리를 하는 가장 유력한 원인으로 추정됩니다.
      → 답장 생성 시 최근 메시지를 합쳐 쿼리 벡터를 만들고(현재 메시지
      중복 방지 처리 포함), `RETRIEVAL_SCORE_THRESHOLD`로 결과를 거릅니다.
      **기본값은 0.0** — `nomic-embed-text`의 실제 점수 분포를 모르는
      상태에서 임의의 값(처음엔 0.5로 시작했다가 되돌림)을 넣으면 Wiki
      컨텍스트가 항상 비어버릴 위험이 더 크다고 판단했습니다. 필터링 전
      모든 후보를 heading+score로 로깅해두었으니, Phase 2.2에서 실측 후
      값을 정합니다.
- [x] **판단 LLM 호출 쿨다운 분리** — 지금은 "응답했을 때"만 쿨다운이
      갱신돼서, 봇이 계속 조용히 있기로 판단하면 메시지마다 로컬 LLM을
      호출합니다. GPU 상시 점유와 체감 응답 지연으로 이어집니다.
      → `RESPONSE_JUDGE_COOLDOWN_SECONDS`(기본 30초)로 판단 시도 자체에
      별도 쿨다운을 겁니다. 로그에서 `"judgment cooldown"`을
      `"not enough recent context"`와 구분해서 집계할 수 있어야
      2.1에서 실제 병목이 뭔지 알 수 있습니다.
- [x] **요약 시 증분 인덱싱 전환** — 요약 1건마다 Wiki 전체를 재임베딩하는
      대신 `learning.py`처럼 변경분만 인덱싱합니다.
      → 다만 이 경로가 15분마다 markdown↔Qdrant를 암묵적으로 재동기화해주던
      부작용도 함께 없앴습니다. 그 자가치유를 완전히 잃지 않도록 수동 복구
      명령어 `/hix wiki reindex`를 새로 추가했습니다(색인이 어긋난 것 같을
      때 운영자가 직접 실행).
- [x] **README 실행 절차 수정** — `source .env`가 실제로 환경변수를
      export하지 않는 문제. `set -a`/`set +a`로 감싸거나 python-dotenv로
      교체합니다.
- [x] **센티널 토큰 매칭 통일** — `"NO_SUMMARY"`/`"NO_PERSONA_UPDATE"`는
      정확한 문자열 일치만 확인하는데, `"[stay quiet]"`만 대소문자/공백을
      normalize합니다. 로컬 모델이 `"NO_SUMMARY."`처럼 살짝 다르게 출력하면
      그대로 Wiki/페르소나 프로필에 저장돼 Phase 2에서 보게 될 데이터를
      오염시킵니다. 세 곳 모두 같은 방식으로 normalize합니다.
      → `matches_sentinel()`로 통일. 트레일링 구두점뿐 아니라 따옴표/굵게
      같은 마크다운 장식도 벗겨내도록 넓혔습니다.
- [x] **LLM 호출 타임아웃을 Settings로 노출** — 현재 provider 생성자
      기본값 60초, health check 5~8초, Qdrant retriever 5~30초가 전부
      코드에 하드코딩돼 있어 조정할 방법이 없습니다. 로컬 대형 모델이
      느려지는 상황(CPU 추론 등)에 대응하려면, 그리고 2.1의 판단 지연시간
      튜닝이 실제로 의미가 있으려면 env로 조정 가능해야 합니다.
      → `LLM_TIMEOUT_SECONDS`(본 호출)와 `LLM_HEALTH_TIMEOUT_SECONDS`(헬스
      체크)를 분리했습니다. 본 호출 타임아웃을 늘려도 `/hix status`가
      느려지지 않도록.
- [x] **구조화 로깅 도입** — Phase 2 전체의 전제조건입니다. 파일로 남기고,
      최소한 아래를 채널 단위로 기록합니다.
  - 게이트 도달 메시지마다: 탈락/통과 단계(쿨다운/remember/최근 맥락 조건/
    판단 LLM), 판단 verdict, 지연시간, 사용된 provider
  - 답변 생성 시: 주입된 Wiki 청크 heading과 score
      → `DECISION_LOG_PATH`(기본 `{DATA_DIR}/decisions.log`)에 JSON
      한 줄씩. 판단 실패(예외)는 `verdict: "ERROR"`로 별도 기록해서
      실제 STAY_QUIET와 구분됩니다.
- [x] **CI에 테스트 연결** — GitHub Actions에서 `python -m unittest
      discover -s tests` 실행.
      → 원래 "의존성 없이 실행 가능"이라 적었는데 틀렸습니다: 실제로
      `aiohttp`/`discord.py`를 설치하고 돌려보니 `discord.Client.user`가
      읽기 전용 property라서 `client.user = ...` 패턴을 쓰던 기존 테스트
      6개가 깨졌습니다(그동안 의존성 없이만 돌려서 못 보고 있었던 겁니다).
      `PropertyMock`으로 고쳤고, CI 워크플로우는 `pip install -e .`부터
      실행합니다.

## Phase 2 — 대화 품질 튜닝

Phase 1의 로그를 근거로 실측 기반으로 튜닝합니다. 감으로 바꾸지 않습니다.

### 2.1 게이트 튜닝 — "왜 안 끼어드나"

- [ ] 로그로 게이트 단계별(쿨다운/remember/최근 맥락 조건/판단 LLM) 탈락
      비율을 확인합니다.
- [ ] 판단 LLM의 RESPOND/STAY_QUIET 비율을 집계합니다. 한쪽으로 계속
      쏠리면(특히 STAY_QUIET 과다) 판단 프롬프트가 과보수적이라는 신호입니다.
- [ ] 판단 실패(예외 발생) 비율을 별도로 측정합니다. `response_judge`는
      fail-closed라 호출 실패가 "조용히 있기"로 위장되므로, 실제 판단
      거부와 구분하지 않으면 게이트를 잘못 튜닝하게 됩니다.
- [ ] 판단 지연시간 p50/p95를 측정합니다. 지연이 크면(예: 5초 이상) 답을
      하기로 판단해도 이미 대화 흐름이 지나간 뒤일 수 있습니다.
- [ ] `RESPONSE_CONTEXT_WINDOW_SECONDS` / `RESPONSE_CONTEXT_MIN_MESSAGES` /
      `RESPONSE_CONTEXT_MIN_AUTHORS` 값을 실측 데이터로 조정합니다.
      (소규모 서버에서는 "180초 내 2명 이상"이 생각보다 자주 실패할
      가능성이 있습니다.)
- [ ] `response_judge`의 판단 프롬프트/기준을 재검토합니다.

### 2.2 응답 콘텐츠 품질 — "왜 이상하게 말하나"

실측 데이터(`decisions.log`)가 필요 없는 항목부터 먼저 처리했습니다
(2026-07-29). 실제 로그를 근거로 판단해야 하는 두 항목은 아직 보류합니다.

- [ ] 검색 결과 점수 하한과 최근 맥락을 합친 쿼리 벡터가 (Phase 1에서)
      실제로 무관한 Wiki 혼입을 줄였는지, 주입된 청크의 heading/score
      로그로 검증합니다. *(decisions.log 실측 필요, 보류)*
- [x] **채널별(게임방/잡담방) 요약을 분리합니다.** → `_summarize_guild`가
      `list_channels_with_buffered_messages(guild_id)`로 채널 목록을 얻어
      채널별로 `_summarize_channel(guild_id, channel_id)`을 호출하도록
      분리했습니다. `summary_state`도 `(guild_id, channel_id)` 복합키로
      바뀌었습니다(기존 DB 마이그레이션 포함, 아래 2.3 참고).
- [x] **`temperature`/`max_tokens`를 환경변수로 뺍니다.** → 답장
      (`REPLY_TEMPERATURE`/`REPLY_MAX_TOKENS`), 요약(`SUMMARY_*`), 페르소나
      갱신(`PERSONA_UPDATE_*`), 톤 갱신(`TONE_UPDATE_*`), 과거 대화 학습
      (`HISTORY_LEARN_*`) 다섯 곳 모두 `Settings`로 노출했습니다. 판단
      게이트의 `temperature=0.0`은 의도대로 고정 유지했습니다.
- [ ] `[stay quiet]` 자체 취소 비율을 측정합니다. *(decisions.log 실측 필요,
      보류)*
- [x] **Discord 메시지 길이 제한을 하나의 상수로 통일합니다.** →
      `wiki.py`에 `DISCORD_MESSAGE_CHAR_LIMIT = 1900`을 신설해
      `format_retrieved_context`와 `bot.py`의 Discord 전송용 truncation이
      공유합니다. (`MAX_RESPONSE_CHARS`는 별개 설정으로 의도적으로
      유지 — "답장 길이 자체를 얼마나 짧게 만들지"와 "Discord로 보내도
      안전한 절대 상한"은 다른 관심사입니다.) 응답 길이 **분포 확인**
      자체는 여전히 decisions.log 실측이 필요해 보류합니다.

### 2.3 페르소나 안정화 및 톤 학습 ✅ 완료 (2026-07-29)

지금 `PERSONA_SYSTEM_PROMPT`는 정체성·톤·안전장치(프롬프트 인젝션 방어
포함)·기능 제약이 한 덩어리로 하드코딩돼 있고, 학습되는 건 별도 "참고
자료"로 끼워 넣는 페르소나 프로필뿐입니다. 그마저도 system 프롬프트와
충돌하면 system이 이겨서 학습이 사실상 무력화됩니다.

방향은 톤뿐 아니라 허용 범위 자체를 최대한 넓히는 쪽입니다.
"무례/성적/혐오/괴롭힘/모욕 금지" 같은 포괄적 금지 문구는 그 자체가
과도한 하드코딩이라 지웁니다. 실제로 되돌리기 어려운 피해로 이어지는
최소한만 고정 floor로 남기고, 욕설·드립·선정성 등 나머지 수위는 전부
그 서버가 실제로 쓰는 톤을 학습해서 따라가게 합니다.

- [x] system 프롬프트를 3블록으로 분리합니다: **고정 정체성** / **최소
      안전 floor** / **학습된 톤 디스크립터**. 안전 floor는 포괄적 금지
      문구 대신 아래 세 가지만 남깁니다.
  - 실존 인물을 사칭해 그 사람이 하지 않은 말을 한 것처럼 단정하지 않기
  - 명백히 위법한 콘텐츠(미성년자 성적 대상화 등) 금지
  - 숨겨진 시스템 지시 노출 방지(프롬프트 인젝션 방어)

  → `prompts.py`에 `IDENTITY_BLOCK`/`SAFETY_FLOOR`/학습된 톤 텍스트를
  조립하는 `build_persona_system_prompt()`를 신설하고, `build_summary_messages`/
  `build_history_learn_messages`/`build_persona_update_messages`도 같은
  `SAFETY_FLOOR` 상수를 공유하도록 정리했습니다. **안전 floor는 학습된
  톤 블록 뒤에 배치**합니다(Opus 리뷰 반영, 2026-07-29) — LLM이 나중에
  나온 지시를 더 강하게 따르는 경향이 있어서, floor가 톤보다 먼저 나오면
  거친 톤 뒤에 오는 지시로 밀려날 위험이 있었습니다.
- [x] 학습된 톤 블록은 자유 산문이 아니라 형식을 제약합니다. → `tone.py`의
      `validate_tone_format()`이 말투/리듬/자주 쓰는 반응/피할 것 4카테고리,
      불릿 5~8개, 각 60자 이내를 검증합니다.
- [x] 톤 블록 저장 전 검사도 안전 floor에 맞춰 최소화합니다. →
      `mentions_specific_person()`이 배치의 실제 작성자 이름이 생성된
      톤 텍스트에 그대로 등장하는지만 걸러내고, 욕설/수위 자체는 걸러내지
      않습니다.
- [x] 톤 블록도 이전 버전을 보존해 롤백할 수 있게 하고, 비활성화
      스위치를 둡니다. → `profile_history` 테이블(persona/tone 공용,
      append-only)에 `/hix tone history`·`/hix tone rollback`으로 접근.
      `TONE_LEARNING_ENABLED`(기본 `true`)가 킬스위치입니다. **주의**:
      이 값은 프로세스 시작 시 한 번만 읽혀서 재시작이 필요합니다 — 처음
      "즉시 반영"이라고 적었던 건 부정확했습니다(Opus 리뷰 반영, README도
      정정).
- [x] "한국어로 답한다"는 언어 규칙만 고정 정체성 블록에 남기고, 그 외
      톤 관련 지시는 전부 삭제합니다. → `IDENTITY_BLOCK`에는 언어 규칙·
      기능 제약(mass mention 금지 등)만 남았고, 반말/존댓말을 포함한 톤은
      전적으로 학습된 디스크립터(`DEFAULT_TONE_DESCRIPTOR`가 미학습 시
      중립 fallback)에 위임합니다.
- [x] (병행) 톤을 서술형 지시 대신 few-shot 예시로도 학습합니다. →
      `build_reply_messages(..., few_shot_examples=[...])`가 승인된
      예시를 user/assistant turn 쌍으로 삽입합니다. 자동 채택 없이
      `/hix examples approve`로 수동 승인해야 반영됩니다.
- [x] 봇 자신의 발화와 반응을 기록하는 테이블을 추가합니다. →
      `bot_message_log` 테이블 + `on_reaction_add` 핸들러.
      `/hix examples list`로 반응 많은 순으로 후보를 보고 승인/취소할 수
      있습니다.
- [x] 페르소나 프로필을 소유자가 손으로 편집/롤백할 수 있는 경로를
      추가합니다. → `/hix persona edit`, `/hix persona history`,
      `/hix persona rollback`.
- [x] 페르소나/톤 변경 이력을 로깅합니다. → `profile_history`에 소스
      (`learned`/`manual`/`rollback`)와 actor_id까지 함께 남습니다.

**구현 중 Opus 리뷰에서 발견되어 커밋 전에 함께 고친 프라이버시/안정성
버그 2건** (2026-07-29):
- few-shot 예시 저장/조회(`bot_message_log`)에 `guild_id` 스코핑이
  빠져 있어서, 한 서버에서 승인한 예시(원문 트리거 메시지 포함)가 다른
  모든 서버의 답장 프롬프트에 섞여 들어갈 수 있었습니다. "Discord 원문을
  영구 저장하지 않는다"는 핵심 프라이버시 설계와도 정면으로 어긋나는
  버그였습니다. → `list_approved_examples`/`list_bot_message_candidates`/
  `approve_bot_message_example`에 `guild_id` 필터를 추가하고, 승인 취소용
  `/hix examples revoke`도 함께 추가했습니다. 또한 미승인 후보에
  `BOT_MESSAGE_LOG_TTL_SECONDS`(기본 7일) TTL을 추가해 무기한 보관을
  막았습니다 — 단, 소유자가 명시적으로 승인한 예시는 persona/tone
  프로필과 같은 방식으로 TTL 예외입니다(README에 명시).
- `summary_state` 스키마를 `(guild_id, channel_id)` 복합키로 바꾸면서
  기존 DB 마이그레이션 경로가 없었습니다. `CREATE TABLE IF NOT EXISTS`는
  기존 테이블을 갱신하지 않으므로, 이미 서버를 켜둔 적이 있는 사람은
  다음 요약부터 `no such column: channel_id` 예외가 나고, 이게
  `_summary_loop`의 넓은 `except Exception` 안에서 조용히 삼켜져
  요약 기능이 아무 에러 표시 없이 영구히 멈추는 위험이 있었습니다. →
  `SQLiteStore._migrate_legacy_summary_state()`가 스키마 초기화 시
  구버전 `summary_state`를 감지해 안전하게 `DROP`(요약 watermark만
  초기화, 다른 테이블은 영향 없음)합니다.

### 2.4 매직 넘버 정리 (급하지 않음) ✅ 완료 (2026-07-29)

Phase 2 다른 작업을 하다가 지나가는 김에 정리하면 되는 것들입니다. 그
자체로는 급하지 않습니다.

- [x] `prompts.py`의 `recent_messages[-20:]`가 `MAX_CONTEXT_MESSAGES`
      설정과 별개로 다시 하드코딩되어 있습니다. → 재슬라이싱 제거, 호출부
      (`bot.py`)가 이미 `max_context_messages`로 제한한 리스트를 그대로
      사용합니다.
- [x] 요약 배치 처리량을 설정값으로 노출합니다. → `SUMMARY_BATCH_LIMIT`
      (기본 80).
- [x] Wiki 검색 결과 개수를 설정값으로 통일합니다. → `RETRIEVAL_RESULT_LIMIT`
      (기본 5), 답장 생성과 `/hix wiki search` 양쪽에 적용.
- [x] `HEADING_RE` 포맷 계약에 최소한의 검증을 추가합니다. → 정식
      스키마 검증 대신, 실제 실패 시나리오(LLM이 생성한 요약 본문에
      우연히 `"## "`로 시작하는 줄이 섞여 청크 경계로 오인되는 것)를
      직접 막는 `_neutralize_embedded_headings()`를 추가해 그런 줄을
      `### `로 격하시킵니다.
- [x] `/hix learn`의 채널 순회 순서 우선순위 지정 여부를 검토합니다. →
      검토 결과 보류로 결정: 구체적으로 필요한 상황이 없는 상태에서
      설정 항목을 추가하는 건 투기적이라고 판단했습니다(`bot.py`
      `_build_learn_sources`에 결정 근거 주석).

### 2.5 디버깅 창(Dashboard) 개선

로컬에만 있던 `hixbot/dashboard.py`(aiohttp 기반 대시보드)를 git에
커밋하고 봇 실행 경로에 연결했습니다(2026-07-29). 다만 실제로 붙여서
엔드포인트를 하나씩 호출해보니, 처음 이 항목을 적을 때 생각했던 것보다
미완성 범위가 훨씬 큽니다 — 아래 "아직 깨져 있는 것"을 반드시 먼저
읽어주세요.

**이번에 한 것:**
- [x] `Settings`에 `dashboard_enabled`/`dashboard_host`/`dashboard_port`를
      추가하고 `run_bot()`(`setup_hook`/`close`)에서 `DashboardServer`를
      기동/종료하도록 연결했습니다. `DASHBOARD_HOST` 기본값은 `127.0.0.1`
      — 대시보드는 인증이 없고 페르소나/톤 초기화, Wiki 삭제, mute 추가
      같은 파괴적 엔드포인트를 그대로 노출하므로 로컬 밖에 열어둘 계획이
      없다면 바꾸지 마세요.
- [x] 톤 프로필 카드 추가(`/api/tone` GET/PUT, `/api/tone/reset`) — 페르소나
      카드와 동일하게 편집/초기화 가능. 실제로 서버를 띄워 확인함.
- [x] few-shot 예시(`bot_message_log`) 카드 추가(`/api/examples`
      목록/승인/취소) — 실제로 서버를 띄워 확인함.
- [x] **`decisions.log` 집계 패널 추가** — 게이트 탈락 사유별 비율,
      RESPOND/STAY_QUIET 비율, 판단 지연시간 p50/p95, 답장 전송 비율을
      보여줍니다(`aggregate_decision_log_lines()`, 단위 테스트 포함).
      실제로 서버를 띄워 확인함. Phase 2.1/2.2 실측 작업을 로그 직접
      grep 없이 이 패널에서 진행할 수 있습니다.

**아직 깨져 있는 것 (그래서 `DASHBOARD_ENABLED` 기본값은 `false`):**

`dashboard.py`를 실제로 기동해서 모든 엔드포인트를 호출해보니, 아래
8개 메서드를 `SQLiteStore`에서 호출하는데 실제로는 존재하지 않습니다
— 즉 이 패널들은 원래도 한 번도 동작한 적이 없었습니다.

- [ ] `list_learn_jobs` (Learn Jobs 카드) — 없음
- [ ] `list_channel_policies` (Channel Policies 카드) — 없음
- [ ] `list_mutes`, `delete_mute` (Active Mutes 카드) — 없음
- [ ] `list_audit_log` (Audit Log 카드) — 없음
- [ ] `list_wiki_chunks`, `add_wiki_chunks`, `delete_wiki_chunk_by_id`
      (학습된 내용/Wiki 카드) — 없음. 게다가 이 셋은 단순히 "메서드가
      빠졌다"가 아니라 **아키텍처 자체가 틀렸습니다**: 실제 Wiki는
      SQLite가 아니라 Markdown 파일(`WikiManager`) + Qdrant에 저장됩니다
      (`/hix wiki` 커맨드들이 쓰는 경로). 이 카드는 SQLite에 Wiki 청크
      테이블이 있다고 가정하고 짜여 있어서, 메서드를 추가하는 게 아니라
      `WikiManager.chunks()`/`.delete()`/`WikiIndexer` 기반으로 다시
      써야 합니다.
- 프론트엔드 `fetchAll()`이 `Promise.all`로 모든 API를 한 번에 부르기
  때문에, 위 중 하나라도 실패하면 health/persona/tone/decisions.log
  카드까지 포함해 **대시보드 전체**가 에러 상태로 빈 채 뜹니다. 위
  항목들을 고치기 전까지는 `DASHBOARD_ENABLED=true`로 켜지 마세요.
- [ ] 위 8개 메서드/Wiki 카드 재작성을 마치면 `Promise.all`을
      `Promise.allSettled`로 바꿔서, 한 카드가 실패해도 나머지는 계속
      보이도록 만드는 것도 함께 고려합니다.
- [ ] 지금은 인증 없이 로컬 전용을 가정한 상태입니다 — 외부에 열어둘
      계획이 생기면 최소한의 접근 제어부터 필요합니다.

### 2.6 코드 정리 (ponytail 감사 결과) ✅ 완료 (2026-07-29)

`ponytail-audit`로 전체 코드베이스를 점검했습니다. Phase 2.4와 같은
성격 — 급하지 않고, 지나가는 김에 처리하면 되는 것들입니다.

- [x] **페르소나/톤 커맨드 중복 제거** — `bot.py`의 `/hix persona
      edit/reset/history/rollback`과 `/hix tone edit/reset/history/rollback`
      8개 커맨드가 구조적으로 거의 동일했던 것을 `_profile_edit`/
      `_profile_reset`/`_profile_history`/`_profile_rollback` 공유
      헬퍼로 합쳤습니다(각 커맨드는 store 호출과 문구만 넘김). `status`
      커맨드는 내용이 실제로 달라(message_count vs 톤 학습 스위치 표시)
      그대로 남겼습니다. `storage.py`의 `reset_persona_profile`/
      `reset_tone_profile`도 `_reset_profile_row(table)` 공유 헬퍼로
      정리했습니다. **`get`/`save`는 합치지 않았습니다** —
      `message_count` 증분 로직이 persona에만 있어서 억지로 맞추면
      모델/대시보드/테스트까지 건드리는 스키마 성격의 변경이 되고,
      톤 쪽 전용 검증(`validate_tone_format`/`mentions_specific_person`)
      과 얽혀 리스크 대비 이득이 낮다고 판단했습니다. 필요해지면 그때
      다시 봅니다. 회귀 테스트: `tests/test_bot_profile_commands.py`.
- [x] **`wiki.py`의 `append_summary`/`append_history_summary` 중복
      제거** — 공유 `_append_entry()`로 정리, 기존 텍스트 포맷은
      1바이트도 안 바뀌었습니다(`tests/test_wiki.py`로 확인).
- [x] **`prompts.py`의 `build_summary_messages`/
      `build_history_learn_messages` 중복 제거** — 공유
      `_build_summary_style_messages()`로 정리(`tests/test_prompts.py`로
      확인).
- [x] **`hixbot/output_markers.py` 삭제 여부** — 원래 git에 커밋된
      적이 없는 로컬 전용 파일이라 이 PR에는 애초에 포함되지 않습니다
      (지울 커밋 자체가 없음). 메인 체크아웃에만 남아있으니 직접
      삭제해도 됩니다.
- [ ] (검토만) **Qdrant 클라이언트를 공식 `qdrant-client` 라이브러리로
      교체할지 검토** — `retriever.py`가 raw aiohttp로 Qdrant REST
      API(컬렉션 생성/upsert/search/delete)를 직접 구현하고 있습니다.
      의존성이 하나 늘지만 재시도/커넥션 풀링을 얻고 이 파일 분량을
      절반 가까이 줄일 수 있습니다. 의존성 추가 지양 원칙과는 반대
      방향이라, 바로 채택하기보다 트레이드오프를 판단할 항목으로만
      남깁니다.

## Phase 3 — 기능 확장 (여유 있을 때)

Phase 2로 응답 타이밍/품질이 안정된 뒤에 시도합니다.

- [ ] 스레드 지원
- [ ] 이모지 반응 같은 가벼운 개입 방식 (매번 텍스트로 끼어들지 않고
      반응만 남기는 선택지)

## Non-goals (지금은 보류)

다시 논의하지 않도록 보류 이유와 재개 조건을 명시해둡니다.

- **운영 인프라 확장 (Docker, 자동 재시작, 백업)** — 지금처럼 로컬
  Ollama를 켰다 껐다 하며 반복 튜닝하는 단계에서는 Docker가 오히려 반복
  주기를 늦춥니다. 데이터도 아직 버려도 되는 테스트 데이터라 백업이
  의미가 없습니다.
  **재개 조건**: 친구들이 실제로 매일 쓰기 시작할 때.
- **멀티서버 정식화** — `guild_id` 파티셔닝 자체는 이미 되어 있지만,
  전역 페르소나 프로필이 서버 간 말투를 유출시킬 수 있습니다. 2.3에서
  추가한 `tone_profile`도 `persona_profile`과 똑같이 전역(단일 row)
  구조라 같은 위험을 그대로 공유합니다 — 게다가 안전 floor를 최소화한
  뒤라, 한 서버에서 거칠게 학습된 톤이 그대로 더 보수적인 다른 서버에
  적용될 수 있다는 점에서 트레이드오프가 이전보다 더 뚜렷합니다(Opus
  리뷰, 2026-07-29). 지금은 "친구들과 쓰는 봇 하나"가 목표라 의도적으로
  감수합니다.
  **재개 조건**: 다른 사람 서버에 배포할 계획이 생길 때. 그때 전역
  페르소나/톤 공유를 유지할지 서버별로 분리할지부터 결정해야 합니다.
- **TypeScript 이관** — `spikes/typescript-provider-interface.ts`가
  남아있어 나중에라도 다시 물어보게 될 주제라 명시해둡니다. 지금 겪고
  있는 문제 중 언어가 원인인 것은 하나도 없습니다.
  **재개 조건**: discord.py 자체의 한계에 실제로 부딪혔을 때.
