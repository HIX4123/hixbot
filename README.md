# hixbot

Hixbot은 소규모 종합게임방+잡담방을 위한 한국어 LLM Discord 봇입니다.
텍스트 채널을 관찰하고 친한 게임 친구처럼 대화에 참여하며, SQLite와
Qdrant 검색을 기반으로 서버 단위 Markdown Wiki를 관리합니다.

## 이 MVP에 포함된 것

- `MESSAGE_CONTENT` 인텐트를 지원하는 Discord 텍스트 봇.
- Ollama를 통한 기본 로컬 LLM.
- OpenAI 호환 Gemini 엔드포인트를 통한 선택적 대체 응답.
- Ollama를 통한 로컬 임베딩.
- Discord 서버별 Markdown Wiki.
- 채널 설정, TTL 메시지 버퍼, 음소거, 감사 로그, 요약 기준점을 저장하는 SQLite.
- Wiki 조각 검색을 위한 Qdrant 벡터 검색.
- 슬래시 명령어:
  - `/hix status`
  - `/hix mute`
  - `/hix config`
  - `/hix learn start`
  - `/hix learn status`
  - `/hix learn stop`
  - `/hix wiki search`
  - `/hix wiki export`
  - `/hix wiki delete`
  - `/hix wiki reindex`
  - `/hix persona status`
  - `/hix persona reset`
  - `/hix persona edit`
  - `/hix persona history`
  - `/hix persona rollback`
  - `/hix tone status`
  - `/hix tone edit`
  - `/hix tone reset`
  - `/hix tone history`
  - `/hix tone rollback`
  - `/hix examples list`
  - `/hix examples approve`
  - `/hix examples revoke`

## 스택 선택

이 MVP는 Python으로 구현되어 있습니다. Discord 이벤트 처리, 로컬 LLM
HTTP 연동, SQLite, RAG 연결부를 작고 단순하게 유지하기 좋기 때문입니다.
동일한 구조를 나중에 옮길 수 있도록 `spikes/`에는 작은 TypeScript
제공자 인터페이스 실험 코드도 포함되어 있습니다.

[docs/stack-comparison.md](docs/stack-comparison.md)를 참고하세요.
Wiki 작성 구조는 [docs/wiki-structure.md](docs/wiki-structure.md)에 정리되어 있습니다.

## 설정

1. 가상환경을 만들고 활성화합니다.

   ```bash
   python -m venv .venv
   source .venv/bin/activate
   ```

2. 의존성을 설치합니다.

   ```bash
   pip install -e .
   ```

3. Qdrant를 시작합니다.

   ```bash
   docker compose up -d qdrant
   ```

4. Ollama를 설치한 뒤 채팅 모델과 임베딩 모델을 받습니다.

   ```bash
   ollama pull qwen2.5:7b-instruct
   ollama pull nomic-embed-text
   ```

5. `.env.example`을 `.env`로 복사하고 Discord 토큰을 채웁니다.

   ```bash
   cp .env.example .env
   ```

6. Discord Developer Portal에서 인텐트를 활성화합니다.
   - Bot 범위: `bot`
   - Command 범위: `applications.commands`
   - Privileged Gateway Intent: `MESSAGE CONTENT INTENT`

7. 봇을 실행합니다. `source .env`만으로는 `KEY=value` 형식의 파일이
   자식 프로세스로 export되지 않으므로 `set -a`로 감싸줍니다.

   ```bash
   set -a
   source .env
   set +a
   python -m hixbot
   ```

## 환경변수

필수:

- `DISCORD_TOKEN`

권장:

- `DISCORD_GUILD_IDS`: 명령어 동기화를 빠르게 하기 위한 쉼표 구분 guild ID 목록.
- `BOT_OWNER_IDS`: 전역 Hixbot 성격 프로필을 조회/초기화할 수 있는 쉼표 구분 Discord user ID 목록.
- `OLLAMA_BASE_URL`: 기본값은 `http://localhost:11434`.
- `OLLAMA_CHAT_MODEL`: 기본값은 `qwen2.5:7b-instruct`.
- `OLLAMA_EMBED_MODEL`: 기본값은 `nomic-embed-text`.
- `GEMINI_API_KEY`: 선택적 대체 응답에 사용.
- `GEMINI_MODEL`: 기본값은 `gemini-3.5-flash`.
- `PRIMARY_PROVIDER`: 기본값은 `ollama`.
- `FALLBACK_PROVIDER`: 기본값은 `gemini`.
- `QDRANT_URL`: 기본값은 `http://localhost:6333`.
- `DATA_DIR`: 기본값은 `./data`.
- `RESPONSE_CONTEXT_WINDOW_SECONDS`: 일반 메시지 응답 판단에 사용할 최근 맥락 시간이며 기본값은 `180`.
- `RESPONSE_CONTEXT_MIN_MESSAGES`: 일반 메시지 응답 판단에 필요한 최근 메시지 수이며 기본값은 `3`.
- `RESPONSE_CONTEXT_MIN_AUTHORS`: 일반 메시지 응답 판단에 필요한 최근 작성자 수이며 기본값은 `2`.
- `RESPONSE_JUDGE_MAX_CONTEXT_MESSAGES`: 판단용 LLM에 전달할 최근 맥락 최대 메시지 수이며 기본값은 `8`.
- `RESPONSE_JUDGE_COOLDOWN_SECONDS`: 채널당 판단용 LLM을 다시 호출하기까지
  최소 대기 시간이며 기본값은 `30`. 실제 응답 쿨다운(채널별 설정)과 별개로,
  판단이 계속 "조용히 있기"로 나올 때도 메시지마다 판단 LLM이 호출되는 것을
  막습니다.
- `RETRIEVAL_SCORE_THRESHOLD`: 답장 생성 시 Wiki 검색 결과를 채택하는 최소
  유사도 점수이며 기본값은 `0.5`. 이 값 미만인 결과는 무관한 내용으로 보고
  버립니다.
- `RETRIEVAL_QUERY_CONTEXT_MESSAGES`: 답장용 Wiki 검색 쿼리를 만들 때 현재
  메시지와 함께 합칠 직전 채널 메시지 수이며 기본값은 `3`. "ㅋㅋ", "ㅇㅇ"
  처럼 짧은 메시지 혼자로는 의미 있는 검색이 되지 않기 때문입니다.
- `RETRIEVAL_RESULT_LIMIT`: Wiki 검색에서 가져올 결과 개수이며 기본값은
  `5`. 답장 생성과 `/hix wiki search` 양쪽에 적용됩니다.
- `SUMMARY_BATCH_LIMIT`: 채널 요약 1회 실행당 처리할 최대 메시지 수이며
  기본값은 `80`.
- `LLM_TIMEOUT_SECONDS`: Ollama/Gemini 채팅·임베딩 호출의 최대 대기 시간이며
  기본값은 `60`. 느린 로컬 CPU 추론 환경이라면 늘려야 할 수 있습니다.
- `LLM_HEALTH_TIMEOUT_SECONDS`: `/hix status`용 health check의 최대 대기
  시간이며 기본값은 `10`. `LLM_TIMEOUT_SECONDS`와 별개로 짧게 유지해야
  상태 확인이 느려지지 않습니다.
- `QDRANT_TIMEOUT_SECONDS`: Qdrant 호출(검색/색인/삭제)의 최대 대기 시간이며
  기본값은 `10`.
- `DECISION_LOG_PATH`: 게이트 판단/판단 LLM 결과/Wiki 검색 후보를 한 줄에
  JSON 객체 하나씩 기록하는 로그 파일 경로이며 기본값은 `{DATA_DIR}/decisions.log`.
  Phase 2 튜닝에 쓰는 실측 데이터가 여기 쌓입니다.
- `TONE_LEARNING_ENABLED`: 학습된 톤 디스크립터 사용 여부이며 기본값은
  `true`. `false`로 두면 학습 자체도 멈추고, 답장 생성 시에도 저장된 톤을
  무시하고 중립적인 기본 문구로 되돌아갑니다 — 톤이 이상해졌을 때 쓰는
  킬스위치입니다. 이 값은 프로세스 시작 시 한 번만 읽히므로, 값을 바꾼
  뒤에는 봇을 재시작해야 적용됩니다 (즉시 반영되지 않습니다).
- `REPLY_TEMPERATURE` / `REPLY_MAX_TOKENS`: 답장 생성 호출의 temperature와
  최대 토큰 수이며 기본값은 각각 `0.8`, `512`.
- `SUMMARY_TEMPERATURE` / `SUMMARY_MAX_TOKENS`: 정기 채널 요약 호출이며
  기본값은 각각 `0.3`, `700`.
- `PERSONA_UPDATE_TEMPERATURE` / `PERSONA_UPDATE_MAX_TOKENS`: 전역 성격
  프로필 갱신 호출이며 기본값은 각각 `0.35`, `700`.
- `TONE_UPDATE_TEMPERATURE` / `TONE_UPDATE_MAX_TOKENS`: 학습된 톤 갱신
  호출이며 기본값은 각각 `0.4`, `400`.
- `HISTORY_LEARN_TEMPERATURE` / `HISTORY_LEARN_MAX_TOKENS`: `/hix learn`
  과거 대화 학습 요약 호출이며 기본값은 각각 `0.25`, `700`.
- `BOT_MESSAGE_LOG_TTL_SECONDS`: few-shot 예시 후보로 기록된 봇 발화(및
  트리거가 된 원문 메시지)를 보관하는 최대 시간이며 기본값은 `604800`
  (7일). 이 기간 내에 `/hix examples approve`로 승인되지 않은 후보는
  자동 삭제됩니다. 승인된 예시는 이 TTL의 예외로, 소유자가 명시적으로
  큐레이션한 콘텐츠이므로 `/hix examples revoke`로 승인을 취소하기
  전까지는 계속 보관됩니다 (아래 개인정보 기본값 참고). **이 7일은
  `MESSAGE_TTL_SECONDS`(기본 6시간)보다 훨씬 길다는 점에 유의하세요** —
  소유자가 반응을 보고 검토할 시간을 주기 위한 의도적인 예외이며,
  일반 메시지 버퍼와 같은 TTL을 적용받지 않습니다.
- `LEARN_BATCH_MESSAGES`: 과거 대화 학습 batch 크기이며 기본값은 `50`.
- `LEARN_SLEEP_SECONDS`: 과거 대화 학습 batch 사이 대기 시간이며 기본값은 `60`.
- `LEARN_HISTORY_TTL_SECONDS`: 과거 대화 학습 원문 TTL이며 기본값은 `21600`.
- `DASHBOARD_ENABLED`: 디버깅용 웹 대시보드 기동 여부이며 기본값은
  `false`. **아직 미완성**입니다 — channel policies/mutes/audit
  log/learn jobs/Wiki 패널이 호출하는 `SQLiteStore` 메서드 중 다수가
  아직 구현되어 있지 않고, Wiki 패널은 애초에 실제 아키텍처(Markdown
  파일 + Qdrant)와 다른, SQLite에 Wiki가 있다고 가정한 코드로 짜여
  있습니다(ROADMAP.md Phase 2.5 참고). 켜면 해당 패널에서 에러가 납니다.
- `DASHBOARD_HOST`: 대시보드가 바인딩할 주소이며 기본값은 `127.0.0.1`
  (loopback). 대시보드는 인증이 없고 페르소나/톤 초기화, Wiki 삭제,
  mute 추가 같은 파괴적인 엔드포인트를 그대로 노출하므로, 로컬 밖에
  열어둘 계획이 없다면 이 값을 바꾸지 마세요.
- `DASHBOARD_PORT`: 대시보드 포트이며 기본값은 `8787`.

## 개인정보 기본값

Hixbot은 Discord 원문 메시지를 영구 저장하지 않습니다. 봇이 답변하고
요약할 수 있도록 최근 메시지만 TTL이 있는 SQLite 버퍼에 저장한 뒤,
서버 Wiki 요약과 전역 성격 프로필 요약만 남깁니다. 운영자는 슬래시 명령어로 Wiki
내용을 내보내거나 삭제할 수 있고, 봇 소유자는 전역 성격 프로필을 조회하거나 초기화할 수 있습니다.

예외적으로, 봇 소유자가 `/hix examples approve`로 few-shot 예시로 승인한
봇 발화와 그 트리거 원문 메시지는 TTL 없이 계속 보관되며, 답장 생성 시
같은 서버의 프롬프트에만 예시로 포함됩니다 (다른 서버로는 유출되지
않습니다). 승인되지 않은 후보는 `BOT_MESSAGE_LOG_TTL_SECONDS` 후
자동 삭제됩니다. 승인을 취소하려면 `/hix examples revoke`를 사용하세요.

## 과거 대화 학습

서버에 처음 봇을 들인 뒤 `/hix learn start`를 실행하면, 봇이 읽을 수 있는
서버 텍스트 채널의 과거 대화를 천천히 훑으며 Wiki 요약을 작성합니다.
작업은 채널별 마지막 message ID를 SQLite에 저장하므로, `/hix learn stop`
이후 다시 `/hix learn start`를 실행해도 처음부터 다시 읽지 않고 저장된
cursor 이후부터 이어서 시작합니다.

- `/hix learn start`: 저장된 cursor 이후부터 서버 전체 과거 대화 학습을 시작합니다.
- `/hix learn status`: 현재 상태, 처리량, 마지막 cursor, 오류를 확인합니다.
- `/hix learn stop`: 현재 batch 정리 후 안전하게 멈춥니다.

## 로컬 테스트

포함된 테스트는 Python `unittest`를 사용하므로 pytest를 설치하지 않아도
실행할 수 있습니다.

```bash
python -m unittest discover -s tests
```
