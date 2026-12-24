# Video Item Finder

동영상 또는 웹캠 화면에서 선택한 물건의 검색어를 생성하고, 쇼핑몰 검색 페이지로 연결하는 로컬 웹 애플리케이션입니다.

## 기술 구성

| 구분 | 기술 |
|---|---|
| 서버 | Python 3.11 이상, FastAPI |
| 화면 | HTML, JavaScript |
| 영상 처리 | OpenCV |
| 설명 및 검색어 생성 | Claude Code CLI (선택 사항) |
| 저장 | SQLite |
| 테스트 | pytest |

## 필요 사양

- Python 3.11 이상 (없으면 uv가 자동으로 설치)
- [uv](https://docs.astral.sh/uv/getting-started/installation/)
- 물건 인식 시: 로그인된 Claude Code CLI, 인터넷 연결
- 웹캠 사용 시: 카메라 및 카메라 접근 권한

GPU는 필요하지 않습니다.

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

기본값은 동작 확인용 가짜 모델입니다. 실제 물건을 인식하려면 [Claude Code CLI](https://code.claude.com/docs)를 설치하고 로그인한 후, 프로젝트 폴더에 `config.local.yaml` 파일을 작성합니다.

```yaml
models:
  backend: claude-cli
```

이 설정에서는 선택한 위치 주변의 이미지가 Anthropic으로 전송되며, 로그인한 계정의 사용량이 차감됩니다. 전송되는 이미지에는 물건 주변의 사람이 포함될 수 있습니다. Claude 이용에는 Anthropic의 약관이 적용되며, 이 저장소에는 AI 모델 파일이 포함되어 있지 않습니다.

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
