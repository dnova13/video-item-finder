# Video Item Finder

동영상 또는 웹캠 화면에서 선택한 물건의 검색어를 생성하고, 쇼핑몰 검색 페이지로 연결하는 로컬 웹 애플리케이션입니다.

## 기술 구성

| 구분 | 기술 |
|---|---|
| 서버 | Python 3.11 이상, FastAPI |
| 화면 | HTML, JavaScript |
| 영상 처리 | OpenCV |
| 설명 및 검색어 생성 | Claude Code CLI, 클라우드 API, Ollama 중 선택 |
| 저장 | SQLite |
| 테스트 | pytest |

## 필요 사양

- Python 3.11 이상 (없으면 uv가 자동으로 설치)
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- 물건 인식 시: 로그인된 Claude Code CLI, 클라우드 API 키, Ollama 서버 중 하나
- 웹캠 사용 시: 카메라 및 카메라 접근 권한

애플리케이션 자체에는 GPU가 필요하지 않습니다. Ollama를 같은 컴퓨터에서 실행하는 경우 `qwen3.5:9b` 모델에 약 6.6GB의 저장 공간이 필요합니다.

## 설치 및 실행

```bash
git clone https://github.com/dnova13/video-item-finder.git
cd video-item-finder
uv sync
uv run python -m app.main
```

브라우저에서 `http://127.0.0.1:8000`에 접속합니다.

## 사용 방법

1. 영상을 추가하거나 웹캠 화면을 멈춥니다.
2. 장면을 선택하고 찾을 물건을 클릭합니다.
3. 검색어를 확인하고 수정합니다.
4. 쇼핑몰 버튼을 눌러 검색하거나 목록에 저장합니다.

macOS에서 웹캠이 열리지 않으면 시스템 설정 > 개인정보 보호 및 보안 > 카메라에서 앱을 실행한 터미널을 허용합니다.

장면 변화 기준, 카메라 번호, 쇼핑몰 주소는 `config.yaml`에서 변경합니다.

## 모델 설정

기본값은 동작 확인용 가짜 모델입니다. 실제 물건을 인식하려면 화면 왼쪽 아래의 **AI 설정**에서 아래 세 가지 중 하나를 선택합니다. **연결 확인**으로 동작을 확인한 후 저장하면 바로 적용됩니다.

| 방식 | 준비 사항 | 비용 |
|---|---|---|
| Claude CLI | [Claude Code CLI](https://code.claude.com/docs) 설치 및 로그인 | 로그인한 계정의 사용량 차감 |
| 클라우드 API | [OpenRouter](https://openrouter.ai/) 등의 API 키 | 사용한 만큼 과금 |
| Ollama 서버 | 이미지를 지원하는 모델 (예: `ollama pull qwen3.5:9b`) | 서버 운영 비용 |

- 클라우드 API는 `chat/completions` 형식을 지원하는 서비스를 사용할 수 있습니다.
- 다른 컴퓨터의 서버는 `https` 주소만 사용할 수 있습니다.
- 선택한 위치 주변의 이미지가 선택한 서비스로 전송되며, 물건 주변의 사람이 포함될 수 있습니다.

설정은 프로젝트 폴더의 `config.local.yaml`과 `.env`에 저장됩니다. API 키는 `.env`에만 저장되며, 두 파일은 Git에 포함되지 않습니다. 파일을 직접 작성하는 경우 `.env.example`을 참고합니다.

## 테스트

```bash
uv run pytest
```

## 제한 사항

- 쇼핑몰 크롤링, 자동 주문, 로그인 및 가격 비교 기능은 제공하지 않습니다.
- 얼굴 인식 및 신원 확인 기능은 제공하지 않습니다.
- AI가 생성한 설명과 검색어는 실제 물건과 다를 수 있습니다.

## 문서

- [설계 문서](DESIGN.md)
