# LCK 라이브

KBO 라이브와 같은 구성의 LCK(리그 오브 레전드) 팬 페이지. 휴대폰 홈 화면에 추가하면 앱처럼 열린다.

- 사이트: 이 저장소 GitHub Pages의 `/lck/`
- 자동 업데이트: `.github/workflows/lck.yml` — 시즌 중 경기 시간에는 5분마다, 그 밖에는 매시 한 번
- 연도: 오른쪽 위에서 올해 시즌과 지난 2년 선택. 지난 연도는 `index.html`의 `SETS`(2025·2026)에 정리한 자료이고, 새 시즌은 자동 갱신. 시즌이 끝나면 그해 자료를 `SETS`에 추가해야 다음 해에도 볼 수 있음
- 대회: 오른쪽 위 메뉴에서 선택. LCK·LCK컵·퍼스트 스탠드·MSI·EWC·KeSPA컵·롤드컵은 `scripts/fetch_lol.py`가 자동 갱신(LoL Esports, 비공식 주소라 바뀌면 고쳐야 할 수 있음). 아시안게임과 지난 연도는 `index.html`의 `COMPS`에 직접 정리
- 소식: `scripts/fetch_news.py` (기사 제목과 링크만)
- 알림: `lck/scripts/notify.py` (ntfy)

Riot Games, LCK와 관계없는 개인 팬 페이지.
