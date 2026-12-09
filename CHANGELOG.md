# Changelog

이 프로젝트의 주요 변경 사항을 기록합니다.
형식은 [Keep a Changelog](https://keepachangelog.com/ko/1.1.0/)를, 버전은 [Semantic Versioning](https://semver.org/lang/ko/)을 따릅니다.

## [Unreleased]

## [0.2.0] - 2026-12-09

### 추가
- LLM 제공자에 **vLLM**, **LM Studio** 항목 추가 (제공자별 안내 문구 표시)
- 서버/API에서 **모델 목록 불러오기**
- 단축키를 직접 눌러 등록하는 **단축키 녹화**
- 라이트 / 다크 / 시스템 테마 (Sun Valley 테마)
- 결과 창 Markdown 미리보기 (제목·목록·표·코드), 원문 보기 전환
- 목록 드래그로 순서 변경, 우클릭 메뉴, 메모 추가
- 정리 중 취소, 진행 표시줄
- 단축키: `Ctrl/⌘+Enter` 생성, `Ctrl/⌘+,` 설정
- 응답 대기 시간 설정, 창 크기 기억

### 변경
- 메인 · 설정 화면 디자인 전면 개편, 문구 간결화
- 설정을 탭(수집 / AI 모델 / 문서 · 화면)으로 정리
- 내용 수정 시 자동 저장 (저장 버튼 제거)
- 연결 테스트 결과를 팝업 대신 창 안에 표시

## [0.1.0] - 2026-12-09

### 추가
- 드래그 후 전역 단축키로 선택 텍스트 수집 (클립보드 자동 복원)
- 클립보드 복사 감지 수집 모드
- 수집 항목 목록: 순서 변경, 삭제, 수정, 중복 무시, 재실행 시 유지
- AI 정리 문서 생성 (Markdown 저장, 원본 자료 첨부)
- LLM 제공자: Ollama, OpenAI 호환(LM Studio 등), OpenAI, Anthropic Claude, Google Gemini
- 긴 자료 자동 분할 정리 후 통합
- 설정 창, 연결 테스트
- Windows / macOS 실행 스크립트
