# collect-factory-template — 0원 반복 수집 뼈대

주제 선정 전 템플릿. 구조는 예시 저장소 2개와 같다.
- ai-threads-factory: https://github.com/viewpointlab/ai-threads-factory
- coupang-hotdeal-factory: https://github.com/viewpointlab/coupang-hotdeal-factory

## 주제 정하면 바꿀 것 3개
1. `config.json` — topic, rss 주소, candidate_limit, draft_count
2. `prompts/collect_ko.md` — 각색 지시문
3. `.github/workflows/collect.yml` — cron 주석 해제하고 시간 설정 (UTC, KST-9시간)

## 세팅
1. 공개(public) 저장소여야 Actions 무료 무제한
2. Settings → Secrets and variables → Actions → `GEMINI_API_KEY` (무료 티어) 등록
3. Actions 탭 → collect-factory → Run workflow (dry_run 먼저) → Issues 탭 생성 확인

## 주의
- 쿠팡 직접 크롤링 금지. 공개 핫딜 커뮤니티/RSS만 수집 (코드에서 coupang.com 차단).
- Actions IP에서 아카라이브는 403 나올 수 있음.
- 자동 게시 없음. Issue·drafts 초안만 만든다.
