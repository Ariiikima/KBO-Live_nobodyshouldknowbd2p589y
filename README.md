# KBO 라이브

FotMob 스타일의 KBO 리그 팬 페이지. 휴대폰에서 홈 화면에 추가하면 앱처럼 열린다.

- 사이트: GitHub Pages
- 자동 업데이트: `.github/workflows/update.yml` 이 시즌 중 경기 시간(한국 14~23시)에는 5분마다, 그 밖에는 하루 한 번 `scripts/fetch_kbo.py` 를 돌려 `data/live.json` 을 갱신한다.
- 데이터 출처: KBO 공식 사이트(koreabaseball.com), 실패 시 네이버 스포츠. 개인 팬 페이지 용도.
- 선수단: `scripts/fetch_rosters.py` 가 주 1회 KBO 등록 선수 전체를 `data/rosters.json` 으로 저장.
- 경기 상세: 진행·종료된 경기는 `scripts/fetch_games.py` 로 박스스코어를 `data/games/<경기ID>.json` 에 저장. 지난 포스트시즌은 '지난 경기 기록 모으기' 워크플로를 수동 실행.
